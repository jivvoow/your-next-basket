"""M2 Item-CF — basket co-purchase similarity (D-014). Definitions: docs/models.md.

Fit (TRAIN-sample history only):
    baskets = past orders;  n_i = baskets containing i;  co(i,j) = baskets with both;  N = baskets
    cosine       sim(i,j) = co / sqrt(n_i * n_j)        symmetric
    conditional  sim(i->j) = co / n_i  = P(j | i)        asymmetric (row i = history item, column j = candidate)
    lift         sim(i,j) = co * N / (n_i * n_j)        symmetric
  products with n_i >= min_support enter the matrix; each row keeps its top `n_neighbors`
  neighbours (self excluded).

Score for user u and candidate j:  sum_{i in history(u)} w_u(i) * sim(i -> j)
    weighting 'binary'  : w = 1 for every past product
    weighting 'recency' : w = M1 score  sum lambda**(n - o)  (D-013, lambda = 0.8)

Variants:
    M2-all : every matrix product may be recommended (incl. already bought)
    M2-new : products the user already bought are excluded (also from fallback slots)
Ties: product_id ascending (stable sort over product-id-sorted columns).
"""

from __future__ import annotations

import time

import numpy as np
import pandas as pd
import scipy.sparse as sp

from ynb.models.m1_personal import score_history
from ynb.recommend.fallback import fill_with_fallback

SIMILARITIES = ("cosine", "conditional", "lift")
WEIGHTINGS = ("binary", "recency")


class ItemCF:
    def __init__(self, similarity: str, min_support: int = 30, n_neighbors: int = 100) -> None:
        if similarity not in SIMILARITIES:
            raise ValueError(f"similarity must be one of {SIMILARITIES}")
        self.similarity = similarity
        self.min_support = min_support
        self.n_neighbors = n_neighbors
        self.products: pd.Index | None = None
        self.S: sp.csr_matrix | None = None
        self.timings: dict[str, float] = {}

    # ---------------------------------------------------------------- fit
    def fit(self, history: pd.DataFrame) -> "ItemCF":
        t = time.perf_counter()
        h = history[["order_id", "product_id"]].drop_duplicates()
        counts = h["product_id"].value_counts()
        self.products = pd.Index(np.sort(counts[counts >= self.min_support].index.to_numpy()), name="product_id")
        n_baskets = h["order_id"].nunique()
        hp = h[h["product_id"].isin(self.products)]
        rows, _ = pd.factorize(hp["order_id"])
        cols = self.products.get_indexer(hp["product_id"])
        x = sp.csr_matrix((np.ones(len(hp), dtype=np.float32), (rows, cols)), shape=(rows.max() + 1, len(self.products)))
        co = (x.T @ x).tocoo()
        n = np.asarray(x.sum(axis=0)).ravel().astype(np.float64)
        off = co.row != co.col  # self-similarity removed here
        r, c, v = co.row[off], co.col[off], co.data[off].astype(np.float64)
        self.timings["cooccurrence_s"] = round(time.perf_counter() - t, 2)

        t = time.perf_counter()
        if self.similarity == "cosine":
            s = v / np.sqrt(n[r] * n[c])
        elif self.similarity == "conditional":
            s = v / n[r]
        else:
            s = v * n_baskets / (n[r] * n[c])
        self.S = self._prune(r, c, s, len(self.products))
        self.timings["similarity_prune_s"] = round(time.perf_counter() - t, 2)
        self.n_baskets = int(n_baskets)
        self.item_counts = pd.Series(n, index=self.products)
        return self

    def _prune(self, r, c, s, p) -> sp.csr_matrix:
        m = sp.csr_matrix((s.astype(np.float32), (r, c)), shape=(p, p))
        m.sort_indices()
        indptr, indices, data = m.indptr, m.indices, m.data
        keep_rows, keep_cols, keep_vals = [], [], []
        k = self.n_neighbors
        for i in range(p):
            a, b = indptr[i], indptr[i + 1]
            if b == a:
                continue
            d, ix = data[a:b], indices[a:b]
            if b - a > k:
                # top-k by similarity, ties -> smaller product index (= smaller product_id)
                order = np.lexsort((ix, -d))[:k]
                d, ix = d[order], ix[order]
            keep_rows.append(np.full(len(ix), i))
            keep_cols.append(ix)
            keep_vals.append(d)
        out = sp.csr_matrix(
            (np.concatenate(keep_vals), (np.concatenate(keep_rows), np.concatenate(keep_cols))), shape=(p, p)
        )
        out.sort_indices()
        return out

    # ---------------------------------------------------------------- scoring
    def _user_weights(self, history: pd.DataFrame, users: pd.Index, weighting: str, lam: float) -> sp.csr_matrix:
        if weighting not in WEIGHTINGS:
            raise ValueError(f"weighting must be one of {WEIGHTINGS}")
        sc = score_history(history[history["user_id"].isin(users)], lam if weighting == "recency" else 1.0)
        w = np.ones(len(sc), dtype=np.float32) if weighting == "binary" else sc["score"].to_numpy(dtype=np.float32)
        col = self.products.get_indexer(sc["product_id"])
        row = users.get_indexer(sc["user_id"])
        ok = col >= 0  # history items outside the matrix contribute nothing
        return sp.csr_matrix((w[ok], (row[ok], col[ok])), shape=(len(users), len(self.products)))

    def top_n(
        self,
        history: pd.DataFrame,
        users: pd.Index,
        n: int,
        weighting: str,
        exclude_history: bool,
        lam: float = 0.8,
        chunk: int = 1000,
    ) -> pd.DataFrame:
        """Top-n (score > 0) per user: user_id, product_id, score, rank. No fallback."""
        users = pd.Index(users)
        W = self._user_weights(history, users, weighting, lam)
        bought = None
        if exclude_history:
            hb = history[history["user_id"].isin(users)][["user_id", "product_id"]].drop_duplicates()
            col = self.products.get_indexer(hb["product_id"])
            ok = col >= 0
            bought = sp.csr_matrix(
                (np.ones(int(ok.sum()), dtype=bool), (users.get_indexer(hb["user_id"])[ok], col[ok])),
                shape=(len(users), len(self.products)),
            )
        out_u, out_p, out_s, out_r = [], [], [], []
        pid = self.products.to_numpy()
        for start in range(0, len(users), chunk):
            sc = (W[start : start + chunk] @ self.S).toarray()
            if bought is not None:
                sc[bought[start : start + chunk].toarray()] = 0.0
            order = np.argsort(-sc, axis=1, kind="stable")[:, :n]  # stable -> product_id asc on ties
            vals = np.take_along_axis(sc, order, axis=1)
            rr, cc = np.nonzero(vals > 0)
            out_u.append(users.to_numpy()[start + rr])
            out_p.append(pid[order[rr, cc]])
            out_s.append(vals[rr, cc])
            out_r.append(cc + 1)
        return pd.DataFrame(
            {"user_id": np.concatenate(out_u), "product_id": np.concatenate(out_p),
             "score": np.concatenate(out_s).astype(float), "rank": np.concatenate(out_r)}
        )

    def recommend(
        self,
        history: pd.DataFrame,
        users: pd.Index,
        fallback_ranking: np.ndarray,
        k: int = 10,
        weighting: str = "binary",
        exclude_history: bool = False,
        lam: float = 0.8,
        explain: bool = False,
    ) -> pd.DataFrame:
        users = pd.Index(users)
        top = self.top_n(history, users, k, weighting, exclude_history, lam).sort_values(["user_id", "rank"])
        partial = top.assign(source="item_cf")[["user_id", "product_id", "score", "source"]]
        if explain:
            partial = self._attach_reasons(partial, history, users, weighting, lam)
        exclude = None
        if exclude_history:
            exclude = history[history["user_id"].isin(users)].groupby("user_id")["product_id"].agg(set).to_dict()
        return fill_with_fallback(partial, users, fallback_ranking, k, exclude=exclude)

    def _attach_reasons(self, partial, history, users, weighting, lam) -> pd.DataFrame:
        """Top contributing past product i for each recommended j and its share of the score."""
        W = self._user_weights(history, users, weighting, lam)
        uidx = users.get_indexer(partial["user_id"])
        jidx = self.products.get_indexer(partial["product_id"])
        St = self.S.T.tocsr()  # row j -> sources i
        best_i, share = [], []
        for u, j in zip(uidx, jidx):
            wrow = W.getrow(u)
            srow = St.getrow(j)
            common, iw, isrc = np.intersect1d(wrow.indices, srow.indices, return_indices=True)
            contrib = wrow.data[iw] * srow.data[isrc]
            m = int(np.argmax(contrib))
            best_i.append(int(self.products[common[m]]))
            share.append(float(contrib[m] / contrib.sum()))
        return partial.assign(because_of=best_i, because_share=share)

    def neighbors(self, product_id: int, top: int = 10) -> pd.DataFrame:
        i = self.products.get_loc(product_id)
        row = self.S.getrow(i)
        o = np.lexsort((row.indices, -row.data))[:top]
        return pd.DataFrame({"product_id": self.products[row.indices[o]], "similarity": row.data[o]})

"""Phase 2-5: analysis helpers for design-oriented EDA.

Scope rule: EDA reads TRAIN-group users only (history + their target baskets).
Validation and test users are never inspected, so design choices made from
these analyses cannot be tuned to the evaluation sets.

Nothing here trains a model. "Coverage" numbers are descriptive ceilings
(how many target items a candidate *pool* contains), not recommendation
performance.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.sparse as sp


def concentration_shares(counts: pd.Series, top_fracs=(0.01, 0.1, 0.2)) -> dict:
    """Share of all purchases captured by the top x% most-purchased products."""
    c = counts.sort_values(ascending=False).to_numpy()
    total = c.sum()
    out = {}
    for f in top_fracs:
        k = max(1, int(round(len(c) * f)))
        out[f"top_{int(f * 100)}pct_products_share"] = round(float(c[:k].sum() / total), 4)
    return out


def repeat_buyer_rate(history: pd.DataFrame) -> pd.DataFrame:
    """Per product: buyers, and share of buyers who bought it in >= 2 orders."""
    per_user = history.groupby(["product_id", "user_id"], observed=True).size()
    g = per_user.groupby(level="product_id")
    return pd.DataFrame({"buyers": g.size(), "repeat_buyer_rate": g.apply(lambda s: float((s >= 2).mean()))})


def basket_matrix(history: pd.DataFrame, products: pd.Index) -> tuple[sp.csr_matrix, pd.Index]:
    """Binary order x product matrix restricted to `products`."""
    h = history[history["product_id"].isin(products)]
    order_codes, order_index = pd.factorize(h["order_id"])
    col = pd.Index(products).get_indexer(h["product_id"])
    x = sp.csr_matrix(
        (np.ones(len(h), dtype=np.float32), (order_codes, col)), shape=(len(order_index), len(products))
    )
    x.data[:] = 1.0
    return x, pd.Index(order_index)


def cooccurrence(x: sp.csr_matrix) -> sp.csr_matrix:
    """Item x item co-purchase counts (same basket), diagonal = item order counts."""
    return (x.T @ x).tocsr()


def cosine_from_cooccurrence(c: sp.csr_matrix) -> sp.csr_matrix:
    """cos(i,j) = co(i,j) / sqrt(n_i * n_j); diagonal removed."""
    d = np.sqrt(c.diagonal()).astype(np.float32)
    d[d == 0] = 1.0
    inv = sp.diags(1.0 / d)
    s = (inv @ c @ inv).tocsr()
    s.setdiag(0)
    s.eliminate_zeros()
    return s


def top_n_excluding(scores: np.ndarray, exclude: np.ndarray, n: int) -> np.ndarray:
    """Row-wise top-n column indices of `scores` (2-D), ignoring excluded cells and zeros."""
    s = np.where(exclude, -np.inf, scores)
    s = np.where(s > 0, s, -np.inf)
    n = min(n, s.shape[1])
    idx = np.argpartition(-s, n - 1, axis=1)[:, :n]
    vals = np.take_along_axis(s, idx, axis=1)
    order = np.argsort(-vals, axis=1, kind="stable")
    idx = np.take_along_axis(idx, order, axis=1)
    vals = np.take_along_axis(vals, order, axis=1)
    return np.where(np.isfinite(vals), idx, -1)


def coverage(candidates: dict[int, set[int]], targets: dict[int, set[int]]) -> dict:
    """Micro share of target items that appear in the candidate pool, plus
    macro mean over users with at least one target item."""
    hit = total = 0
    per_user = []
    for u, t in targets.items():
        if not t:
            continue
        c = candidates.get(u, set())
        h = len(t & c)
        hit += h
        total += len(t)
        per_user.append(h / len(t))
    return {
        "target_items": total,
        "covered_items": hit,
        "micro_coverage": round(hit / total, 4) if total else None,
        "macro_coverage": round(float(np.mean(per_user)), 4) if per_user else None,
        "users": len(per_user),
    }

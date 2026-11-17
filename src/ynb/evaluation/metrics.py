"""Per-user ranking metrics (D-006). Definitions with worked examples: docs/metrics.md.

All metrics are computed per user, then averaged over users (macro).
Binary relevance: a recommended product is relevant iff it is in the user's
target basket T. Recall denominator is |T|; NDCG's ideal DCG places
min(|T|, K) relevant items at the top.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.evaluation.schema import FALLBACK_SOURCE


def _ideal_dcg(n_relevant: pd.Series, k: int) -> pd.Series:
    gains = np.concatenate([[0.0], np.cumsum(1.0 / np.log2(np.arange(2, k + 2)))])  # gains[m] = IDCG with m relevant
    return n_relevant.clip(upper=k).astype(int).map(lambda m: gains[m])


def per_user_metrics(
    recs: pd.DataFrame,
    targets: pd.DataFrame,
    users: pd.Index,
    unknown_ids: set[int] | frozenset[int] = frozenset(),
    ks: tuple[int, ...] = (5, 10),
) -> pd.DataFrame:
    """One row per user with recall/precision/ndcg/hit@k, repeat/new/unknown recall@k,
    and the fallback share of the top-k list.

    Segment recalls are NaN for users without such target items (excluded, not zero).
    """
    users = pd.Index(users, name="user_id")
    t = targets.loc[targets["user_id"].isin(users), ["user_id", "product_id", "is_repeat"]].copy()
    t["is_unknown"] = t["product_id"].isin(unknown_ids)
    size = t.groupby("user_id").size().reindex(users)
    if size.isna().any() or (size == 0).any():
        raise ValueError("every evaluated user must have at least one target item")
    n_rep = t.groupby("user_id")["is_repeat"].sum().reindex(users)
    n_new = size - n_rep
    n_unk = t.groupby("user_id")["is_unknown"].sum().reindex(users)

    r = recs[["user_id", "rank", "product_id", "source"]].merge(t, on=["user_id", "product_id"], how="left")
    r["rel"] = r["is_repeat"].notna()
    r["rel_repeat"] = r["rel"] & (r["is_repeat"] == 1)
    r["rel_new"] = r["rel"] & (r["is_repeat"] == 0)
    r["rel_unknown"] = r["rel"] & r["is_unknown"].fillna(False).astype(bool)
    r["disc"] = 1.0 / np.log2(r["rank"] + 1.0)
    r["is_fallback"] = r["source"].astype(str) == FALLBACK_SOURCE

    out = pd.DataFrame(index=users)
    out["n_targets"] = size.astype(int)
    out["n_targets_repeat"] = n_rep.astype(int)
    out["n_targets_new"] = n_new.astype(int)
    out["n_targets_unknown"] = n_unk.astype(int)
    for k in ks:
        top = r[r["rank"] <= k]
        g = top.groupby("user_id")
        hits = g["rel"].sum().reindex(users, fill_value=0)
        dcg = (top["rel"] * top["disc"]).groupby(top["user_id"]).sum().reindex(users, fill_value=0.0)
        out[f"recall@{k}"] = hits / size
        out[f"precision@{k}"] = hits / k
        out[f"ndcg@{k}"] = dcg / _ideal_dcg(size, k)
        out[f"hit@{k}"] = (hits > 0).astype(float)
        out[f"recall_repeat@{k}"] = (g["rel_repeat"].sum().reindex(users, fill_value=0) / n_rep).where(n_rep > 0)
        out[f"recall_new@{k}"] = (g["rel_new"].sum().reindex(users, fill_value=0) / n_new).where(n_new > 0)
        out[f"recall_unknown@{k}"] = (g["rel_unknown"].sum().reindex(users, fill_value=0) / n_unk).where(n_unk > 0)
        out[f"fallback_share@{k}"] = g["is_fallback"].mean().reindex(users)
        # contribution split: hits from the model's own items vs from fallback slots
        fb_hits = (top["rel"] & top["is_fallback"]).groupby(top["user_id"]).sum().reindex(users, fill_value=0)
        fb_new = (top["rel_new"] & top["is_fallback"]).groupby(top["user_id"]).sum().reindex(users, fill_value=0)
        out[f"recall_model@{k}"] = (hits - fb_hits) / size
        out[f"recall_fallback@{k}"] = fb_hits / size
        out[f"recall_new_model@{k}"] = ((g["rel_new"].sum().reindex(users, fill_value=0) - fb_new) / n_new).where(n_new > 0)
        out[f"recall_new_fallback@{k}"] = (fb_new / n_new).where(n_new > 0)
    return out


def within_candidate_metrics(
    recs: pd.DataFrame, candidates: pd.DataFrame, targets: pd.DataFrame, users: pd.Index, ks=(5, 10)
) -> pd.DataFrame:
    """Ranking quality restricted to targets that reached the candidate pool.

    POPULATION DIFFERS from final metrics: only users with >= 1 target inside
    their candidate pool are included (others are absent from this frame).
    Relevant set = T ∩ C; denominators use |T ∩ C|.
    """
    users = pd.Index(users, name="user_id")
    t = targets.loc[targets["user_id"].isin(users), ["user_id", "product_id"]]
    tc = t.merge(candidates[["user_id", "product_id"]].drop_duplicates(), on=["user_id", "product_id"], how="inner")
    tc["rel"] = True
    n_rel = tc.groupby("user_id").size()
    pop = pd.Index(n_rel.index, name="user_id")
    r = recs[recs["user_id"].isin(pop)][["user_id", "rank", "product_id"]].merge(tc, on=["user_id", "product_id"], how="left")
    r["rel"] = r["rel"].fillna(False).astype(bool)
    r["disc"] = 1.0 / np.log2(r["rank"] + 1.0)
    out = pd.DataFrame(index=pop)
    out["n_targets_in_candidates"] = n_rel
    for k in ks:
        top = r[r["rank"] <= k]
        hits = top.groupby("user_id")["rel"].sum().reindex(pop, fill_value=0)
        dcg = (top["rel"] * top["disc"]).groupby(top["user_id"]).sum().reindex(pop, fill_value=0.0)
        out[f"cand_recall@{k}"] = hits / n_rel
        out[f"cand_ndcg@{k}"] = dcg / _ideal_dcg(n_rel, k)
    return out


def candidate_recall(candidates: pd.DataFrame, targets: pd.DataFrame, users: pd.Index) -> pd.DataFrame:
    """Candidate-stage Recall@N: share of target items present in the (unranked) pool.
    Population = all evaluated users. Missed targets cannot be recovered by any ranker."""
    users = pd.Index(users, name="user_id")
    t = targets.loc[targets["user_id"].isin(users), ["user_id", "product_id", "is_repeat"]]
    c = candidates[["user_id", "product_id"]].drop_duplicates()
    m = t.merge(c.assign(in_c=True), on=["user_id", "product_id"], how="left")
    m["in_c"] = m["in_c"].fillna(False).astype(bool)
    g = m.groupby("user_id")
    out = pd.DataFrame(index=users)
    out["pool_size"] = c.groupby("user_id").size().reindex(users, fill_value=0)
    out["candidate_recall"] = g["in_c"].mean().reindex(users)
    rep = m[m["is_repeat"] == 1].groupby("user_id")["in_c"].mean()
    new = m[m["is_repeat"] == 0].groupby("user_id")["in_c"].mean()
    out["candidate_recall_repeat"] = rep.reindex(users)
    out["candidate_recall_new"] = new.reindex(users)
    return out

"""Candidate generation for the M3 ranker (D-015).

A candidate pool is the union of sources; each (user, product) row carries a
flag per source so coverage can be attributed:
    hist  : user's own past products, top-H by M1 score (H=None -> all)
    cond  : M2-new top-N, conditional probability + recency (D-014 selection)
    cos   : M2-new top-N', cosine + binary (diversification source, D-015 C)
    pop   : popularity top-P, never-bought only (EDA baseline source)
Targets missing from the pool can never be recommended by the ranker.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.models.m1_personal import score_history

SOURCES = ("hist", "cond", "cos", "pop")


def history_candidates(history: pd.DataFrame, users: pd.Index, lam: float, top_h: int | None) -> pd.DataFrame:
    s = score_history(history[history["user_id"].isin(users)], lam)
    s = s.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
    s["m1_rank"] = s.groupby("user_id").cumcount() + 1
    if top_h is not None:
        s = s[s["m1_rank"] <= top_h]
    return s[["user_id", "product_id", "m1_rank", "orders_since_last"]]


def popularity_new_candidates(history: pd.DataFrame, users: pd.Index, ranking: np.ndarray, p: int) -> pd.DataFrame:
    bought = history[history["user_id"].isin(users)].groupby("user_id")["product_id"].agg(set).to_dict()
    rows = []
    for u in users:
        seen = bought.get(u, set())
        picked = [int(x) for x in ranking[: p + len(seen)] if x not in seen][:p]
        rows.extend((u, x) for x in picked)
    return pd.DataFrame(rows, columns=["user_id", "product_id"])


def union_pool(parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """parts: source name -> frame with user_id, product_id. Returns one row per
    (user, product) with boolean in_<source> flags."""
    frames = []
    for name, df in parts.items():
        if name not in SOURCES:
            raise ValueError(f"unknown source {name}")
        f = df[["user_id", "product_id"]].drop_duplicates()
        for s in SOURCES:
            f[f"in_{s}"] = s == name
        frames.append(f)
    long = pd.concat(frames, ignore_index=True)
    flags = [f"in_{n}" for n in SOURCES]
    if not long.duplicated(["user_id", "product_id"]).any():
        return long.sort_values(["user_id", "product_id"]).reset_index(drop=True)
    return long.groupby(["user_id", "product_id"], as_index=False, sort=True)[flags].max()


def pool_size_stats(pool: pd.DataFrame, users: pd.Index) -> dict:
    size = pool.groupby("user_id").size().reindex(users, fill_value=0)
    q = size.quantile([0.5, 0.9, 0.95, 0.99])
    return {
        "mean": round(float(size.mean()), 2),
        "median": float(q[0.5]),
        "p90": float(q[0.9]),
        "p95": float(q[0.95]),
        "p99": float(q[0.99]),
        "max": int(size.max()),
        "total_rows": int(size.sum()),
    }

"""Shared popularity fallback (D-006): every model returns exactly K items."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.evaluation.schema import FALLBACK_SOURCE


def fill_with_fallback(
    partial: pd.DataFrame,
    users: pd.Index,
    ranking: np.ndarray,
    k: int,
    exclude: dict[int, set[int]] | None = None,
) -> pd.DataFrame:
    """Keep each user's first K rows of `partial` (already in rank order) and append
    popularity-ranked products not yet listed until the user has exactly K rows.

    partial: user_id, product_id, score, source (+ optional explanation columns).
    ranking: product ids, most popular first. Appended rows get source='popularity_fallback'.
    exclude: optional per-user products the fallback must also skip (e.g. M2-new
             keeps its "never bought" constraint for fallback slots).
    """
    users = pd.Index(users)
    p = partial[partial["user_id"].isin(users)].copy()
    p["rank"] = p.groupby("user_id").cumcount() + 1
    p = p[p["rank"] <= k]
    have = p.groupby("user_id").size().reindex(users, fill_value=0)
    need = have[have < k]
    rows = []
    listed = p[p["user_id"].isin(need.index)].groupby("user_id")["product_id"].agg(set).to_dict()
    head = ranking[: 2 * k]
    for u, n in need.items():
        seen = listed.get(u, set())
        if exclude is not None:
            seen = seen | exclude.get(u, set())
        pool = head if len(seen) <= k else ranking
        picked = [int(x) for x in pool if x not in seen][: k - n]
        if len(picked) < k - n:  # long exclusion lists: scan the full ranking
            picked = [int(x) for x in ranking if x not in seen][: k - n]
        rows.extend((u, n + i + 1, x, 0.0, FALLBACK_SOURCE) for i, x in enumerate(picked))
    fb = pd.DataFrame(rows, columns=["user_id", "rank", "product_id", "score", "source"])
    out = pd.concat([p, fb], ignore_index=True) if len(fb) else p
    cols = ["user_id", "rank", "product_id", "score", "source"] + [c for c in p.columns if c not in ("user_id", "rank", "product_id", "score", "source")]
    return out[cols].sort_values(["user_id", "rank"]).reset_index(drop=True)

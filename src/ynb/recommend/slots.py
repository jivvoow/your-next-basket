"""Role-separated slot lists (D-018 option C experiment).

final list (K) = repeat slot (top-r of a repeat model, past products only)
               + new slot (top-(K - used) of M2-new, never-bought products only)
Order: repeat items first (ranks 1..), then new items — mirrors the two UI sections.
If the customer has fewer than r past products, the unused repeat slots go to
more M2-new items; if still short, popularity fallback (never-bought only).
Within each slot the source model's ranking is preserved.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.recommend.fallback import fill_with_fallback


def _rank_within(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
    return df.assign(_r=df.groupby("user_id").cumcount() + 1)


def compose_slots(
    repeat_ranked: pd.DataFrame,
    new_ranked: pd.DataFrame,
    users: pd.Index,
    n_repeat: int,
    k: int,
    fallback_ranking: np.ndarray,
    bought: dict[int, set[int]],
) -> pd.DataFrame:
    """repeat_ranked / new_ranked: user_id, product_id, score. Returns a K-row-per-user table."""
    rep = _rank_within(repeat_ranked[repeat_ranked["user_id"].isin(users)])
    rep = rep[rep["_r"] <= n_repeat]
    used = rep.groupby("user_id").size().reindex(users, fill_value=0)
    new = _rank_within(new_ranked[new_ranked["user_id"].isin(users)])
    new = new[new["_r"] <= (k - new["user_id"].map(used))]
    rep = rep.assign(source="personal", _block=0)
    new = new.assign(source="item_cf", _block=1)
    parts = pd.concat([rep, new], ignore_index=True).sort_values(["user_id", "_block", "_r"], kind="mergesort")
    partial = parts[["user_id", "product_id", "score", "source"]]
    return fill_with_fallback(partial, users, fallback_ranking, k, exclude=bought)

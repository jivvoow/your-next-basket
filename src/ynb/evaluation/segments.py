"""Evaluation segments with the bins fixed in D-003 (do not change without a decision)."""

from __future__ import annotations

import pandas as pd

HISTORY_EDGES = [2, 5, 10, 20, 40, 99]
HISTORY_LABELS = ["3-5", "6-10", "11-20", "21-40", "41-99"]
BASKET_EDGES = [0, 4, 7, 11, 16, 10**6]
BASKET_LABELS = ["1-4", "5-7", "8-11", "12-16", "17+"]


def assign_segments(users: pd.DataFrame) -> pd.DataFrame:
    """users needs user_id, n_prior_orders, target_size. Returns index=user_id."""
    u = users.set_index("user_id")
    out = pd.DataFrame(index=u.index)
    out["history_bin"] = pd.cut(u["n_prior_orders"].astype(int), HISTORY_EDGES, labels=HISTORY_LABELS)
    out["basket_bin"] = pd.cut(u["target_size"].astype(int), BASKET_EDGES, labels=BASKET_LABELS)
    if out.isna().any().any():
        raise ValueError("segment assignment produced NaN — value outside fixed bins")
    return out

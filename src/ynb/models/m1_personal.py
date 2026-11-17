"""M1 Personal — recency-weighted purchase frequency (D-013).

    Score(u, i) = sum over past orders o in which u bought i of  lambda ** (n - o)
    n = the user's last past order number (the order right before the target)

lambda = 1  -> plain purchase count;  lambda < 1 -> recent purchases weigh more.
Candidates are the user's own past products only; fewer than K -> popularity
fallback (source 'popularity_fallback'). Ties: product_id ascending (D-006).
The explanation fields are the exact inputs of the score.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.recommend.fallback import fill_with_fallback


def score_history(history: pd.DataFrame, lam: float) -> pd.DataFrame:
    """history: user_id, order_id, order_number, product_id (strictly before target)."""
    if not 0 < lam <= 1:
        raise ValueError("lambda must be in (0, 1]")
    h = history[["user_id", "order_number", "product_id"]]
    n = h.groupby("user_id")["order_number"].transform("max")
    w = np.power(lam, (n - h["order_number"]).to_numpy(dtype=float))
    s = (
        h.assign(w=w, n_orders=n)
        .groupby(["user_id", "product_id"], sort=False)
        .agg(score=("w", "sum"), freq=("w", "size"), last_order=("order_number", "max"), n_orders=("n_orders", "first"))
        .reset_index()
    )
    s["orders_since_last"] = (s["n_orders"] - s["last_order"] + 1).astype(int)  # 1 = bought in the latest past order
    return s


class PersonalModel:
    def __init__(self, lam: float) -> None:
        self.lam = float(lam)

    def recommend(self, history: pd.DataFrame, users: pd.Index, fallback_ranking: np.ndarray, k: int = 10) -> pd.DataFrame:
        s = score_history(history[history["user_id"].isin(users)], self.lam)
        s = s.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
        s = s.groupby("user_id", sort=False).head(k)
        partial = s.assign(source="personal")[
            ["user_id", "product_id", "score", "source", "freq", "n_orders", "orders_since_last"]
        ]
        return fill_with_fallback(partial, users, fallback_ranking, k)

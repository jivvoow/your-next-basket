"""Popularity ranking used as the shared fallback (D-006) — and later by M0.

Fitted on history rows passed in (callers pass TRAIN-sample history only, so
leakage check 3 applies). Ties: product_id ascending (D-006).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def popularity_counts(history: pd.DataFrame) -> pd.Series:
    """Number of orders containing each product."""
    return history.groupby("product_id").size().rename("count")


def popularity_ranking(history: pd.DataFrame) -> np.ndarray:
    c = popularity_counts(history).reset_index()
    c = c.sort_values(["count", "product_id"], ascending=[False, True], kind="mergesort")
    return c["product_id"].to_numpy()

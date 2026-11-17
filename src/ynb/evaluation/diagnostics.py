"""Diagnostic recommenders for validating the harness itself (NOT models).

* oracle: recommends the user's true target items first -> the best any
  recommender could do at K under our metric definitions.
* random: uniform random items -> chance level.
Both fill missing slots with the shared popularity fallback.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.recommend.fallback import fill_with_fallback  # noqa: F401  (re-exported for tests)


def oracle_recommender(targets: pd.DataFrame, users: pd.Index, ranking: np.ndarray, k: int) -> pd.DataFrame:
    t = targets[targets["user_id"].isin(users)].sort_values(["user_id", "product_id"])
    partial = t[["user_id", "product_id"]].assign(score=1.0, source="oracle")
    return fill_with_fallback(partial, users, ranking, k)


def random_recommender(users: pd.Index, catalog: np.ndarray, k: int, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for u in users:
        picks = rng.choice(catalog, size=k, replace=False)
        rows.extend((u, i + 1, int(p), float(k - i), "random") for i, p in enumerate(picks))
    return pd.DataFrame(rows, columns=["user_id", "rank", "product_id", "score", "source"])

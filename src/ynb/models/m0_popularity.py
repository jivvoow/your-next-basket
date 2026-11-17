"""M0 Popularity — non-personalised baseline (D-003, D-013).

Fitted on TRAIN-sample history only. Every user receives the same top-K list
(already-bought items included: it is a non-personalised baseline).
source = 'popularity' (distinct from 'popularity_fallback').
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.recommend.popularity import popularity_counts


class PopularityModel:
    def __init__(self) -> None:
        self.counts: pd.Series | None = None
        self.ranking: np.ndarray | None = None

    def fit(self, history: pd.DataFrame) -> "PopularityModel":
        c = popularity_counts(history).reset_index()
        c = c.sort_values(["count", "product_id"], ascending=[False, True], kind="mergesort")
        self.counts = c.set_index("product_id")["count"]
        self.ranking = c["product_id"].to_numpy()
        return self

    def recommend(self, users: pd.Index, k: int = 10) -> pd.DataFrame:
        if self.ranking is None:
            raise RuntimeError("fit() first")
        top = self.ranking[:k]
        n = len(users)
        return pd.DataFrame(
            {
                "user_id": np.repeat(np.asarray(users), k),
                "rank": np.tile(np.arange(1, k + 1), n),
                "product_id": np.tile(top, n),
                "score": np.tile(self.counts.loc[top].to_numpy(dtype=float), n),
                "source": "popularity",
                "pop_rank": np.tile(np.arange(1, k + 1), n),
                "pop_count": np.tile(self.counts.loc[top].to_numpy(), n),
            }
        )

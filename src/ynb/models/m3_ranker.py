"""M3 LightGBM LambdaRank ranker (D-016).

Query group = one customer's candidate list. Rows must be sorted by user_id
(validate_groups). Groups without any positive candidate give zero gradient
and are dropped from TRAINING only.
Scores are ranking scores, not probabilities.
"""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from ynb.features.m3_features import CATEGORICAL, attach_labels, validate_groups
from ynb.recommend.fallback import fill_with_fallback

BASE_PARAMS = {
    "objective": "lambdarank",
    "metric": "ndcg",
    "eval_at": [10],
    "verbosity": -1,
    "deterministic": True,
    "force_row_wise": True,
    "num_threads": 4,
    "seed": 0,
    "feature_fraction": 0.9,
}


def make_dataset(feats: pd.DataFrame, labels: np.ndarray, cols: list[str], drop_no_positive: bool, reference=None):
    df = feats.assign(_y=labels)
    if drop_no_positive:
        pos = df.groupby("user_id")["_y"].transform("max") > 0
        df = df[pos]
    sizes = df.groupby("user_id", sort=True).size().to_numpy()
    validate_groups(df, sizes)
    cats = [c for c in CATEGORICAL if c in cols]
    ds = lgb.Dataset(df[cols], label=df["_y"].to_numpy(), group=sizes, categorical_feature=cats,
                     free_raw_data=False, reference=reference)
    return ds, {"rows": int(len(df)), "groups": int(len(sizes)), "positives": int(df["_y"].sum())}


class LambdaRanker:
    def __init__(self, cols: list[str], params: dict, num_boost_round: int = 1000, early_stopping: int = 50) -> None:
        self.cols = cols
        self.params = {**BASE_PARAMS, **params}
        self.num_boost_round = num_boost_round
        self.early_stopping = early_stopping
        self.booster: lgb.Booster | None = None
        self.info: dict = {}

    def fit(self, tr_feats, tr_targets, va_feats, va_targets) -> "LambdaRanker":
        dtr, itr = make_dataset(tr_feats, attach_labels(tr_feats, tr_targets), self.cols, drop_no_positive=True)
        dva, iva = make_dataset(va_feats, attach_labels(va_feats, va_targets), self.cols, drop_no_positive=False, reference=dtr)
        evals: dict = {}
        self.booster = lgb.train(
            self.params, dtr, num_boost_round=self.num_boost_round, valid_sets=[dva], valid_names=["inner_val"],
            callbacks=[lgb.early_stopping(self.early_stopping, verbose=False), lgb.record_evaluation(evals)],
        )
        self.info = {"train": itr, "inner_val": iva, "best_iteration": int(self.booster.best_iteration),
                     "inner_val_lgb_ndcg@10_note": "LightGBM counts groups without positives as 1; use the harness for selection"}
        return self

    def score(self, feats: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(feats[self.cols], num_iteration=self.booster.best_iteration)

    def recommend(self, feats: pd.DataFrame, users: pd.Index, fallback_ranking: np.ndarray, k: int = 10) -> pd.DataFrame:
        s = feats[["user_id", "product_id", "src_personal"]].assign(score=self.score(feats))
        s = s.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
        s = s.groupby("user_id", sort=False).head(k)
        s["source"] = np.where(s["src_personal"] > 0, "personal", "item_cf")
        return fill_with_fallback(s[["user_id", "product_id", "score", "source"]], users, fallback_ranking, k)

    def importance(self) -> pd.DataFrame:
        return pd.DataFrame({
            "feature": self.cols,
            "gain": self.booster.feature_importance("gain", iteration=self.booster.best_iteration),
            "split": self.booster.feature_importance("split", iteration=self.booster.best_iteration),
        }).sort_values("gain", ascending=False)

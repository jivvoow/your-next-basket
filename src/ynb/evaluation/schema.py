"""Recommendation-table contract and validation (D-006).

Every model must return exactly K rows per evaluated user:
    user_id, rank (1..K), product_id, score, source
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REC_COLUMNS = ["user_id", "rank", "product_id", "score", "source"]

MODEL_SOURCES = frozenset({"personal", "item_cf", "popularity", "popularity_fallback"})
DIAGNOSTIC_SOURCES = frozenset({"oracle", "random"})
FALLBACK_SOURCE = "popularity_fallback"


class RecTableError(ValueError):
    """The recommendation table violates the contract; evaluation is refused."""


def validate_recs(
    recs: pd.DataFrame,
    expected_users: pd.Index,
    k: int,
    allow_diagnostic_sources: bool = False,
) -> None:
    """Refuse malformed tables instead of silently computing wrong metrics."""
    missing_cols = [c for c in REC_COLUMNS if c not in recs.columns]
    if missing_cols:
        raise RecTableError(f"missing columns: {missing_cols}")

    allowed = MODEL_SOURCES | (DIAGNOSTIC_SOURCES if allow_diagnostic_sources else frozenset())
    bad_source = set(recs["source"].astype(str).unique()) - allowed
    if bad_source:
        raise RecTableError(f"invalid source values: {sorted(bad_source)}")

    if recs[["user_id", "rank", "product_id"]].isna().any().any():
        raise RecTableError("null user_id/rank/product_id")
    if not np.isfinite(recs["score"].to_numpy(dtype=float)).all():
        raise RecTableError("score must be finite")

    users = pd.Index(recs["user_id"].unique())
    extra = users.difference(expected_users)
    missing = pd.Index(expected_users).difference(users)
    if len(extra):
        raise RecTableError(f"{len(extra)} users not in the evaluation population (e.g. {list(extra[:3])})")
    if len(missing):
        raise RecTableError(f"{len(missing)} evaluation users have no recommendations (e.g. {list(missing[:3])})")

    per_user = recs.groupby("user_id").size()
    if (per_user != k).any():
        bad = per_user[per_user != k]
        raise RecTableError(f"{len(bad)} users do not have exactly K={k} rows (e.g. {bad.head(3).to_dict()})")

    if recs.duplicated(["user_id", "product_id"]).any():
        raise RecTableError("duplicate product within a user's list")
    ranks_ok = recs.groupby("user_id")["rank"].apply(lambda r: sorted(r.tolist()) == list(range(1, k + 1)))
    if not ranks_ok.all():
        raise RecTableError("ranks must be exactly 1..K per user")

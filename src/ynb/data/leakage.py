"""Phase 2-4: the five leakage checks (D-001 3.4).

Each check returns a dict with an `ok` flag plus the counts behind it, so the
same functions back both the unit tests (synthetic data, including deliberately
leaky code) and the real-data report.

What each check catches is written in its docstring and in
docs/design-proposal.md 3.4.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from ynb.data.split import KAGGLE_TEST, SPLIT_GROUPS, Tables


# 1 ---------------------------------------------------------------- temporal


def check_temporal(history: pd.DataFrame, users: pd.DataFrame) -> dict:
    """Catches: feature input that contains the target order or anything after it
    (e.g. history accidentally built from order_products__train, or a filter
    using <= instead of <)."""
    h = history.merge(users[["user_id", "target_order_number", "target_order_id"]], on="user_id", how="left")
    late = int((h["order_number"] >= h["target_order_number"]).sum())
    target_rows = int(h["order_id"].isin(users["target_order_id"]).sum())
    unknown_user = int(h["target_order_number"].isna().sum())
    return {
        "history_rows": int(len(h)),
        "rows_at_or_after_target": late,
        "rows_from_target_orders": target_rows,
        "rows_of_unknown_users": unknown_user,
        "ok": late == 0 and target_rows == 0 and unknown_user == 0,
    }


# 2 ---------------------------------------------------------------- label perturbation


def perturb_targets(train: pd.DataFrame, n_products: int, seed: int = 0) -> pd.DataFrame:
    """Replace every target product with a random one and shuffle row order."""
    rng = np.random.default_rng(seed)
    out = train.copy()
    out["product_id"] = rng.integers(1, n_products + 1, size=len(out)).astype(train["product_id"].dtype)
    return out.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def check_invariant_to_targets(
    build_fn: Callable[[Tables, pd.DataFrame], pd.DataFrame | pd.Series],
    tables: Tables,
    users: pd.DataFrame,
    n_products: int,
    seed: int = 0,
) -> dict:
    """Catches: any feature/statistics code path that reads the target basket
    contents (directly or through a join), because its output changes when only
    the answers change."""
    base = build_fn(tables, users)
    perturbed_tables = Tables(tables.orders, tables.prior, perturb_targets(tables.train, n_products, seed))
    other = build_fn(perturbed_tables, users)
    try:
        if isinstance(base, pd.Series):
            pd.testing.assert_series_equal(base, other)
        else:
            pd.testing.assert_frame_equal(base, other)
        same = True
    except AssertionError:
        same = False
    return {"output_rows": int(len(base)), "identical_after_perturbing_targets": same, "ok": same}


def perturb_target_order_context(orders: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Randomise dow / hour / days_since_prior_order of every target order (eval_set != prior)."""
    rng = np.random.default_rng(seed)
    o = orders.copy()
    m = (o["eval_set"] != "prior").to_numpy()
    n = int(m.sum())
    for col, hi in (("order_dow", 7), ("order_hour_of_day", 24), ("days_since_prior_order", 31)):
        if col in o.columns:
            o.loc[m, col] = rng.integers(0, hi, size=n).astype(o[col].dtype)
    return o


def check_invariant_to_target_context(build_fn, tables: Tables, users: pd.DataFrame, seed: int = 0) -> dict:
    """Catches: features that read the FUTURE order's weekday, hour or days-since-prior
    (forbidden by D-016) — output must not change when only those values change."""
    base = build_fn(tables, users)
    other = build_fn(Tables(perturb_target_order_context(tables.orders, seed), tables.prior, tables.train), users)
    try:
        pd.testing.assert_frame_equal(base, other)
        same = True
    except AssertionError:
        same = False
    return {"identical_after_perturbing_target_order_context": same, "ok": same}


# 3 ---------------------------------------------------------------- split independence


def restrict_to_users(tables: Tables, user_ids: pd.Index) -> Tables:
    o = tables.orders[tables.orders["user_id"].isin(user_ids)]
    keep = o["order_id"]
    return Tables(o, tables.prior[tables.prior["order_id"].isin(keep)], tables.train[tables.train["order_id"].isin(keep)])


def check_split_independence(
    fit_fn: Callable[[Tables, pd.DataFrame], pd.DataFrame | pd.Series],
    tables: Tables,
    users: pd.DataFrame,
    fit_groups: tuple[str, ...] = ("train",),
    fit_user_ids: pd.Index | None = None,
) -> dict:
    """Catches: 'global' statistics (popularity, co-purchase similarity, scalers)
    that silently use validation/test/kaggle_test users' data. The result must be
    identical when every non-fit user is deleted from the data."""
    fit_users = (
        pd.Index(fit_user_ids)
        if fit_user_ids is not None
        else pd.Index(users.loc[users["group"].isin(fit_groups), "user_id"])
    )
    full = fit_fn(tables, users)
    restricted = fit_fn(restrict_to_users(tables, fit_users), users[users["user_id"].isin(fit_users)])
    try:
        if isinstance(full, pd.Series):
            pd.testing.assert_series_equal(full, restricted)
        else:
            pd.testing.assert_frame_equal(full.reset_index(drop=True), restricted.reset_index(drop=True))
        same = True
    except AssertionError:
        same = False
    return {
        "fit_population": "explicit user ids" if fit_user_ids is not None else list(fit_groups),
        "fit_users": int(len(fit_users)),
        "identical_without_other_users": same,
        "ok": same,
    }


# 4 ---------------------------------------------------------------- split overlap


def check_split_overlap(users: pd.DataFrame, orders: pd.DataFrame) -> dict:
    """Catches: a user listed twice or in two groups, users missing a group, and
    orders of one user ending up in different groups."""
    dup_users = int(users["user_id"].duplicated().sum())
    missing_group = int(users["group"].isna().sum())
    per_group = {g: set(users.loc[users["group"] == g, "user_id"]) for g in users["group"].cat.categories}
    pairs = {}
    names = list(per_group)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            pairs[f"{a}&{b}"] = len(per_group[a] & per_group[b])
    o = orders[["user_id"]].merge(users[["user_id", "group"]], on="user_id", how="left")
    orders_without_group = int(o["group"].isna().sum())
    users_in_orders = orders["user_id"].nunique()
    return {
        "users": int(len(users)),
        "users_in_orders": int(users_in_orders),
        "duplicate_user_rows": dup_users,
        "users_without_group": missing_group,
        "pairwise_overlap": pairs,
        "orders_without_group": orders_without_group,
        "ok": dup_users == 0
        and missing_group == 0
        and all(v == 0 for v in pairs.values())
        and orders_without_group == 0
        and len(users) == users_in_orders,
    }


# 5 ---------------------------------------------------------------- unlabeled answers


def check_unlabeled_excluded(users: pd.DataFrame, targets: pd.DataFrame, orders: pd.DataFrame) -> dict:
    """Catches: Kaggle test users (no public answer) leaking into train/val/test,
    or their empty target orders being treated as real answers."""
    kt = users.loc[users["kaggle_eval_set"] == "test"]
    misgrouped = int((kt["group"] != KAGGLE_TEST).sum())
    labelled_wrong = int(((users["kaggle_eval_set"] != "test") & (users["group"] == KAGGLE_TEST)).sum())
    test_order_ids = orders.loc[orders["eval_set"] == "test", "order_id"]
    target_rows_kaggle_test = int(targets["user_id"].isin(kt["user_id"]).sum())
    target_rows_test_orders = int(targets["order_id"].isin(test_order_ids).sum())
    labelled_users = users.loc[users["group"].isin(SPLIT_GROUPS), "user_id"]
    labelled_without_target = int((~labelled_users.isin(targets["user_id"])).sum())
    return {
        "kaggle_test_users": int(len(kt)),
        "kaggle_test_users_not_in_kaggle_test_group": misgrouped,
        "labelled_users_in_kaggle_test_group": labelled_wrong,
        "target_rows_of_kaggle_test_users": target_rows_kaggle_test,
        "target_rows_from_test_orders": target_rows_test_orders,
        "labelled_users_without_target_rows": labelled_without_target,
        "ok": misgrouped == 0
        and labelled_wrong == 0
        and target_rows_kaggle_test == 0
        and target_rows_test_orders == 0
        and labelled_without_target == 0,
    }


# ---------------------------------------------------------------- probes


def probe_product_counts(tables: Tables, users: pd.DataFrame) -> pd.Series:
    """Stand-in 'global statistic' used by checks 2 and 3 until Phase 3 features
    exist: purchase counts per product from train-group history. Not a model."""
    from ynb.data.split import history_before_target

    h = history_before_target(tables, users, groups=("train",))
    return h.groupby("product_id").size().sort_index().rename("count")

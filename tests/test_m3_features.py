"""M3 feature + ranker tests (D-016). Synthetic data only.

Leakage tests run the REAL feature builder: target perturbation, target-order
context perturbation (weekday/hour/days of the future order), split independence.
"""

import numpy as np
import pandas as pd
import pytest

from ynb.data.leakage import (
    check_invariant_to_target_context,
    check_invariant_to_targets,
    check_split_independence,
)
from ynb.data.split import SplitConfig, Tables, build_targets, build_users, history_before_target
from ynb.features.m3_features import (
    BASE_FEATURES,
    CONTEXT_FEATURES,
    build_features,
    up_day_features,
    validate_groups,
)
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker

N_PRODUCTS = 30


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(5)
    orders, prior, train = [], [], []
    oid = 1
    for uid in range(1, 161):
        n = int(rng.integers(4, 9))
        for k in range(1, n + 1):
            last = k == n
            es = ("test" if uid % 7 == 0 else "train") if last else "prior"
            dsp = np.nan if k == 1 else float(rng.integers(0, 31))
            orders.append((oid, uid, es, k, int(rng.integers(0, 7)), int(rng.integers(0, 24)), dsp))
            if es != "test":
                for i, p in enumerate(rng.choice(np.arange(1, N_PRODUCTS + 1), size=int(rng.integers(2, 7)), replace=False)):
                    (train if es == "train" else prior).append((oid, int(p), i + 1))
            oid += 1
    o = pd.DataFrame(orders, columns=["order_id", "user_id", "eval_set", "order_number", "order_dow", "order_hour_of_day", "days_since_prior_order"])
    cols = ["order_id", "product_id", "add_to_cart_order"]
    t = Tables(o, pd.DataFrame(prior, columns=cols), pd.DataFrame(train, columns=cols))
    users = build_users(t, SplitConfig("s", 100, 60, 20, 20))
    products = pd.DataFrame({"product_id": np.arange(1, N_PRODUCTS + 1), "aisle_id": np.arange(1, N_PRODUCTS + 1) % 5 + 1,
                             "department_id": np.arange(1, N_PRODUCTS + 1) % 3 + 1})
    return t, users, products


def feature_pipeline(products, with_context):
    def run(tables, users):
        stats_ids = pd.Index(users.loc[users["group"] == "train", "user_id"])
        cf = ItemCF("conditional", min_support=2).fit(history_before_target(tables, users[users["user_id"].isin(stats_ids)], groups=("train",)))
        val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"])
        return build_features(tables, users, val_ids, stats_ids, cf, products, {3}, with_context)
    return run


@pytest.mark.parametrize("ctx", [False, True])
def test_feature_columns_and_sorting(world, ctx):
    t, users, products = world
    f = feature_pipeline(products, ctx)(t, users)
    assert list(f.columns) == ["user_id", "product_id"] + BASE_FEATURES + (CONTEXT_FEATURES if ctx else [])
    assert f["user_id"].is_monotonic_increasing
    assert not f.duplicated(["user_id", "product_id"]).any()
    validate_groups(f, f.groupby("user_id").size().to_numpy())


@pytest.mark.parametrize("ctx", [False, True])
def test_features_invariant_to_target_baskets(world, ctx):
    t, users, products = world
    assert check_invariant_to_targets(feature_pipeline(products, ctx), t, users, n_products=N_PRODUCTS)["ok"]


@pytest.mark.parametrize("ctx", [False, True])
def test_features_never_read_future_order_weekday_hour_days(world, ctx):
    t, users, products = world
    assert check_invariant_to_target_context(feature_pipeline(products, ctx), t, users)["ok"]


def test_target_context_check_catches_a_leaky_feature(world):
    t, users, products = world

    def leaky(tables, us):
        f = feature_pipeline(products, False)(tables, us)
        tgt = us[["user_id", "target_order_id"]].merge(tables.orders[["order_id", "order_dow"]], left_on="target_order_id", right_on="order_id")
        return f.merge(tgt[["user_id", "order_dow"]], on="user_id", how="left")

    assert not check_invariant_to_target_context(leaky, t, users)["ok"]


@pytest.mark.parametrize("ctx", [False, True])
def test_product_stats_ignore_other_users(world, ctx):
    t, users, products = world
    keep = pd.Index(users.loc[users["group"].isin(["train", "val"]), "user_id"])
    assert check_split_independence(feature_pipeline(products, ctx), t, users, fit_user_ids=keep)["ok"]


def test_up_day_features_exclude_gap_to_target():
    hist = pd.DataFrame({"user_id": [1, 1, 1], "order_id": [11, 13, 12], "product_id": [5, 5, 6]})
    horders = pd.DataFrame({"user_id": [1, 1, 1], "order_id": [11, 12, 13], "order_number": [1, 2, 3],
                            "days_since_prior_order": [np.nan, 7.0, 10.0]})
    f = up_day_features(hist, horders).set_index("product_id")
    assert f.loc[5, "ctx_up_days_since_last"] == 0  # bought in the last past order
    assert f.loc[5, "ctx_up_mean_gap_days"] == 17  # day 0 -> day 17
    assert f.loc[6, "ctx_up_days_since_last"] == 10 and np.isnan(f.loc[6, "ctx_up_mean_gap_days"])


def test_validate_groups_rejects_unsorted():
    f = pd.DataFrame({"user_id": [2, 1, 1]})
    with pytest.raises(ValueError):
        validate_groups(f, np.array([1, 2]))


def test_ranker_trains_and_returns_k_items(world):
    t, users, products = world
    stats_ids = pd.Index(users.loc[users["group"] == "train", "user_id"])
    cf = ItemCF("conditional", min_support=2).fit(history_before_target(t, users[users["user_id"].isin(stats_ids)], groups=("train",)))
    targets = build_targets(t, users)
    tr_ids, va_ids = stats_ids[: len(stats_ids) // 2], stats_ids[len(stats_ids) // 2 :]
    ftr = build_features(t, users, tr_ids, stats_ids, cf, products, {3}, False)
    fva = build_features(t, users, va_ids, stats_ids, cf, products, {3}, False)
    m = LambdaRanker(BASE_FEATURES, {"learning_rate": 0.1, "num_leaves": 7, "min_data_in_leaf": 5}, num_boost_round=20, early_stopping=5)
    m.fit(ftr, targets, fva, targets)
    recs = m.recommend(fva, pd.Index(sorted(va_ids)), np.arange(1, N_PRODUCTS + 1), k=5)
    assert (recs.groupby("user_id").size() == 5).all()
    assert set(recs["source"]) <= {"personal", "item_cf", "popularity_fallback"}
    assert m.info["train"]["groups"] <= len(tr_ids)

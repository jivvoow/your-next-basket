"""M3 explanation + serving-path tests (D-020). Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ynb.data.split import history_before_target, history_orders
from ynb.features.m3_features import BASE_FEATURES, build_features, features_from_history, product_stats
from ynb.models.explain_m3 import check_additivity, contributions, coverage_of_positive, reasons
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker
from tests.test_m3_features import N_PRODUCTS, world  # noqa: F401  (fixture reuse)


@pytest.fixture(scope="module")
def trained(world):  # noqa: F811
    from ynb.data.split import build_targets

    t, users, products = world
    stats_ids = pd.Index(users.loc[users["group"] == "train", "user_id"])
    cf = ItemCF("conditional", min_support=2).fit(history_before_target(t, users[users["user_id"].isin(stats_ids)], groups=("train",)))
    targets = build_targets(t, users)
    tr, va = stats_ids[: len(stats_ids) // 2], stats_ids[len(stats_ids) // 2 :]
    ftr = build_features(t, users, tr, stats_ids, cf, products, {3}, False)
    fva = build_features(t, users, va, stats_ids, cf, products, {3}, False)
    m = LambdaRanker(BASE_FEATURES, {"learning_rate": 0.1, "num_leaves": 7, "min_data_in_leaf": 5}, 30, 10).fit(ftr, targets, fva, targets)
    return t, users, products, stats_ids, cf, m, fva


def test_contributions_sum_to_raw_score(trained):
    *_, m, fva = trained
    X = fva[BASE_FEATURES]
    c = contributions(m.booster, X)
    assert check_additivity(m.booster, X, c) < 1e-5


def test_reasons_only_from_positive_contributions_with_real_values(trained):
    *_, m, fva = trained
    X = fva[BASE_FEATURES]
    c = contributions(m.booster, X)
    for i in range(min(50, len(X))):
        for r in reasons(fva.iloc[i], c.iloc[i]):
            assert r["contribution"] > 0
            assert c.iloc[i][r["feature"]] == pytest.approx(r["contribution"])
            assert "확률" not in r["text"]
        cov = coverage_of_positive(c.iloc[i])
        assert np.isnan(cov) or 0 <= cov <= 1


def test_per_user_serving_path_equals_batch_path(trained):
    t, users, products, stats_ids, cf, m, fva = trained
    val = users[users["group"] == "val"]
    batch = build_features(t, users, pd.Index(val["user_id"]), stats_ids, cf, products, {3}, True)
    pstats, p_dow, p_hour = product_stats(t, users, stats_ids, products, {3})
    for uid in val["user_id"].head(5):
        one = users[users["user_id"] == uid]
        h = history_before_target(t, one, groups=("val",))
        ho = history_orders(t, one, groups=("val",))
        single = features_from_history(h, ho, pd.Index([uid]), cf, pstats, p_dow, p_hour, True)
        expected = batch[batch["user_id"] == uid].reset_index(drop=True)
        pd.testing.assert_frame_equal(single, expected)

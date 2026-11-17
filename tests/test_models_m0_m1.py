"""M0 / M1 tests (D-013). Synthetic data only."""

import re

import numpy as np
import pandas as pd
import pytest

from ynb.data.leakage import check_invariant_to_targets, check_split_independence
from ynb.data.split import SplitConfig, Tables, build_users, history_before_target
from ynb.evaluation.schema import validate_recs
from ynb.models.explain import explain_row
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel, score_history


def hist_rows(user, purchases: dict[int, list[int]]):
    """purchases: order_number -> product ids."""
    return [(user, user * 1000 + o, o, p) for o, ps in purchases.items() for p in ps]


def H(rows):
    return pd.DataFrame(rows, columns=["user_id", "order_id", "order_number", "product_id"])


def test_score_matches_decision_log_example():
    # D-013 example: lambda 0.8, n = 10; X bought in orders 1-5, Y in 9-10
    h = H(hist_rows(1, {o: ([7] if o <= 5 else []) + ([8] if o >= 9 else []) for o in range(1, 11)} | {6: [99]}))
    s = score_history(h, 0.8).set_index("product_id")
    assert s.loc[7, "score"] == pytest.approx(sum(0.8 ** (10 - o) for o in range(1, 6)))  # ~1.10
    assert s.loc[8, "score"] == pytest.approx(1.8)
    assert s.loc[8, "orders_since_last"] == 1 and s.loc[7, "orders_since_last"] == 6
    assert s.loc[7, "freq"] == 5 and s.loc[7, "n_orders"] == 10


def test_lambda_one_is_plain_count():
    h = H(hist_rows(1, {1: [1, 2], 2: [1], 3: [1, 3]}))
    s = score_history(h, 1.0).set_index("product_id")
    assert s["score"].to_dict() == {1: 3.0, 2: 1.0, 3: 1.0}


def test_lambda_validation():
    with pytest.raises(ValueError):
        score_history(H(hist_rows(1, {1: [1]})), 0.0)


def test_m1_order_ties_and_fallback():
    h = H(hist_rows(1, {1: [5, 3], 2: [5]}) + hist_rows(2, {o: list(range(10 * o, 10 * o + 12)) for o in (1,)}))
    ranking = np.array([3, 900, 901, 902, 903, 904, 905, 906, 907, 908, 909])
    recs = PersonalModel(1.0).recommend(h, pd.Index([1, 2, 3]), ranking, k=10)
    validate_recs(recs, pd.Index([1, 2, 3]), 10)
    u1 = recs[recs["user_id"] == 1]
    assert u1["product_id"].tolist()[:2] == [5, 3]  # 5 bought twice, then 3
    assert (u1["source"].iloc[2:] == "popularity_fallback").all()
    assert 3 not in u1["product_id"].iloc[2:].tolist()  # fallback skips already-listed items
    u2 = recs[recs["user_id"] == 2]
    assert u2["product_id"].tolist() == list(range(10, 20))  # 12 tied items -> product_id ascending
    assert (u2["source"] == "personal").all()
    u3 = recs[recs["user_id"] == 3]  # no history -> all fallback
    assert (u3["source"] == "popularity_fallback").all()


def test_explanation_uses_score_inputs():
    h = H(hist_rows(1, {1: [5], 2: [6], 3: [5, 6], 4: [5]}))
    recs = PersonalModel(0.9).recommend(h, pd.Index([1]), np.array([1, 2, 3, 4, 7, 8, 9, 10, 11, 12]), k=10)
    top = recs.iloc[0]
    text = explain_row(top)
    assert top["product_id"] == 5
    assert f"최근 {int(top['n_orders'])}번 주문 중 {int(top['freq'])}번 구매" in text
    assert "직전 주문" in text  # bought in order 4 = last past order
    shown = float(re.search(r"추천 점수 ([0-9.]+)", text).group(1))
    assert shown == pytest.approx(0.9**3 + 0.9**1 + 1.0, abs=0.005)
    assert "확률" not in text


def test_m0_same_list_for_all_users_with_tie_rule():
    h = H(hist_rows(1, {1: [3, 2], 2: [3]}) + hist_rows(2, {1: [2, 1]}))
    m = PopularityModel().fit(h)
    assert m.ranking.tolist() == [2, 3, 1]  # 2 and 3 tie (2 orders) -> product_id ascending
    recs = m.recommend(pd.Index([1, 2]), k=3)
    assert recs[recs["user_id"] == 1]["product_id"].tolist() == recs[recs["user_id"] == 2]["product_id"].tolist()
    assert (recs["source"] == "popularity").all()
    assert "구매 순위 1위" in explain_row(recs.iloc[0])


# ---------------------------------------------------------------- leakage checks with the real model code


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(7)
    orders, prior, train = [], [], []
    oid = 1
    for uid in range(1, 121):
        n = int(rng.integers(4, 8))
        for k in range(1, n + 1):
            last = k == n
            es = ("test" if uid % 6 == 0 else "train") if last else "prior"
            orders.append((oid, uid, es, k))
            if es != "test":
                for i, p in enumerate(rng.choice(np.arange(1, 41), size=int(rng.integers(1, 6)), replace=False)):
                    (train if es == "train" else prior).append((oid, int(p), i + 1))
            oid += 1
    o = pd.DataFrame(orders, columns=["order_id", "user_id", "eval_set", "order_number"])
    cols = ["order_id", "product_id", "add_to_cart_order"]
    t = Tables(o, pd.DataFrame(prior, columns=cols), pd.DataFrame(train, columns=cols))
    users = build_users(t, SplitConfig("s", 100, 60, 20, 20))
    return t, users


def m1_pipeline(tables, users):
    """Full M1 path: M0 popularity (train users) as fallback + M1 on val users' own history."""
    pop = PopularityModel().fit(history_before_target(tables, users, groups=("train",)))
    val = pd.Index(users.loc[users["group"] == "val", "user_id"].sort_values())
    h = history_before_target(tables, users, groups=("val",))
    return PersonalModel(0.8).recommend(h, val, pop.ranking, k=10).reset_index(drop=True)


def test_m1_pipeline_invariant_to_target_perturbation(world):
    t, users = world
    assert check_invariant_to_targets(m1_pipeline, t, users, n_products=40)["ok"]


def test_m1_pipeline_ignores_users_outside_train_and_val(world):
    t, users = world
    assert check_split_independence(m1_pipeline, t, users, fit_groups=("train", "val"))["ok"]


def test_independence_check_catches_m0_fitted_on_val(world):
    t, users = world

    def leaky(tables, u):
        return PopularityModel().fit(history_before_target(tables, u, groups=("train", "val", "test"))).counts

    assert not check_split_independence(leaky, t, users, fit_groups=("train",))["ok"]

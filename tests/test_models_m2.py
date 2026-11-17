"""M2 Item-CF tests (D-014). Synthetic data only."""

import math

import numpy as np
import pandas as pd
import pytest

from ynb.data.leakage import check_invariant_to_targets, check_split_independence
from ynb.data.split import SplitConfig, Tables, build_users, history_before_target
from ynb.evaluation.schema import validate_recs
from ynb.models.explain import explain_row
from ynb.models.m2_itemcf import ItemCF

A, B, C, D = 1, 2, 3, 4


def baskets(lists, user=9):
    rows = []
    for o, items in enumerate(lists, start=1):
        rows += [(user, 100 + o, o, p) for p in items]
    return pd.DataFrame(rows, columns=["user_id", "order_id", "order_number", "product_id"])


@pytest.fixture
def h3():
    # baskets: {A,B}, {A,B}, {A,C}  -> n_A=3, n_B=2, n_C=1, co(A,B)=2, co(A,C)=1, N=3
    return baskets([[A, B], [A, B], [A, C]])


def sim(m: ItemCF, i, j):
    return m.S[m.products.get_loc(i), m.products.get_loc(j)]


def test_similarity_formulas_and_direction(h3):
    cos = ItemCF("cosine", min_support=1).fit(h3)
    assert sim(cos, A, B) == pytest.approx(2 / math.sqrt(3 * 2))
    assert sim(cos, A, B) == pytest.approx(sim(cos, B, A))  # symmetric
    cond = ItemCF("conditional", min_support=1).fit(h3)
    assert sim(cond, A, B) == pytest.approx(2 / 3)  # P(B|A)
    assert sim(cond, B, A) == pytest.approx(1.0)  # P(A|B): every B basket has A -> asymmetric
    lift = ItemCF("lift", min_support=1).fit(h3)
    assert sim(lift, A, B) == pytest.approx(2 * 3 / (3 * 2))  # = 1.0, A is everywhere
    assert sim(lift, A, C) == pytest.approx(1 * 3 / (3 * 1))


def test_no_self_neighbors(h3):
    for s in ("cosine", "conditional", "lift"):
        m = ItemCF(s, min_support=1).fit(h3)
        assert m.S.diagonal().sum() == 0


def test_min_support_and_neighbor_pruning():
    h = baskets([[A, B, C, D], [A, B], [A, C], [A, D], [B, C]])
    m = ItemCF("cosine", min_support=3, n_neighbors=1).fit(h)
    assert set(m.products) == {A, B, C}  # D bought in 2 baskets < 3
    assert (np.diff(m.S.indptr) <= 1).all()  # one neighbour per row
    assert m.neighbors(A, top=1)["product_id"].iloc[0] in (B, C)


def test_all_vs_new_filter_and_new_only_fallback(h3):
    m = ItemCF("cosine", min_support=1).fit(h3)
    hist = baskets([[A, B]], user=1)
    ranking = np.array([A, B, C, 50, 51, 52, 53, 54, 55, 56, 57])
    all_ = m.recommend(hist, pd.Index([1]), ranking, k=5, exclude_history=False)
    new = m.recommend(hist, pd.Index([1]), ranking, k=5, exclude_history=True)
    validate_recs(all_, pd.Index([1]), 5)
    validate_recs(new, pd.Index([1]), 5)
    assert {A, B} & set(all_.loc[all_["source"] == "item_cf", "product_id"])  # already-bought allowed
    assert not {A, B} & set(new["product_id"])  # never bought only, incl. fallback slots
    assert new.iloc[0]["product_id"] == C and new.iloc[0]["source"] == "item_cf"
    assert (new["source"].iloc[1:] == "popularity_fallback").all()


def test_binary_vs_recency_weighting_changes_scores(h3):
    m = ItemCF("cosine", min_support=1).fit(baskets([[A, B], [A, B], [A, C], [C, D], [C, D]]))
    hist = baskets([[A], [A], [A], [C]], user=1)  # A long ago & often, C most recent
    b = m.top_n(hist, pd.Index([1]), 5, "binary", exclude_history=True)
    r = m.top_n(hist, pd.Index([1]), 5, "recency", exclude_history=True, lam=0.5)
    assert set(b["product_id"]) == set(r["product_id"]) == {B, D}
    sb = b.set_index("product_id")["score"]
    sr = r.set_index("product_id")["score"]
    assert sb[D] / sb[B] != pytest.approx(sr[D] / sr[B])


def test_reproducible(h3):
    m = ItemCF("lift", min_support=1).fit(h3)
    hist = baskets([[A], [B]], user=1)
    r1 = m.recommend(hist, pd.Index([1, 2]), np.arange(10, 30), k=5, weighting="recency")
    r2 = m.recommend(hist, pd.Index([1, 2]), np.arange(10, 30), k=5, weighting="recency")
    pd.testing.assert_frame_equal(r1, r2)


def test_explanation_points_to_contributing_history_item(h3):
    m = ItemCF("cosine", min_support=1).fit(baskets([[A, B], [A, B], [C, D], [C, D], [A, C]]))
    hist = baskets([[A]], user=1)
    recs = m.recommend(hist, pd.Index([1]), np.arange(10, 30), k=3, exclude_history=True, explain=True)
    top = recs.iloc[0]
    assert top["product_id"] == B and top["because_of"] == A and top["because_share"] == pytest.approx(1.0)
    text = explain_row(top, names={A: "Milk"})
    assert "'Milk'을(를) 구매한 고객이 함께 구매" in text and "확률" not in text


# ---------------------------------------------------------------- leakage with real M2 code


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(11)
    orders, prior, train = [], [], []
    oid = 1
    for uid in range(1, 151):
        n = int(rng.integers(4, 8))
        for k in range(1, n + 1):
            last = k == n
            es = ("test" if uid % 6 == 0 else "train") if last else "prior"
            orders.append((oid, uid, es, k))
            if es != "test":
                for i, p in enumerate(rng.choice(np.arange(1, 31), size=int(rng.integers(2, 6)), replace=False)):
                    (train if es == "train" else prior).append((oid, int(p), i + 1))
            oid += 1
    o = pd.DataFrame(orders, columns=["order_id", "user_id", "eval_set", "order_number"])
    cols = ["order_id", "product_id", "add_to_cart_order"]
    t = Tables(o, pd.DataFrame(prior, columns=cols), pd.DataFrame(train, columns=cols))
    return t, build_users(t, SplitConfig("s", 100, 60, 20, 20))


def m2_pipeline(exclude_history):
    def run(tables, users):
        fit_hist = history_before_target(tables, users, groups=("train",))
        m = ItemCF("cosine", min_support=2).fit(fit_hist)
        val = pd.Index(users.loc[users["group"] == "val", "user_id"].sort_values())
        h = history_before_target(tables, users, groups=("val",))
        return m.recommend(h, val, np.arange(1, 31), k=5, exclude_history=exclude_history).reset_index(drop=True)

    return run


@pytest.mark.parametrize("exclude", [False, True])
def test_m2_invariant_to_targets(world, exclude):
    t, users = world
    assert check_invariant_to_targets(m2_pipeline(exclude), t, users, n_products=30)["ok"]


@pytest.mark.parametrize("exclude", [False, True])
def test_m2_similarity_ignores_val_test_users(world, exclude):
    t, users = world
    assert check_split_independence(m2_pipeline(exclude), t, users, fit_groups=("train", "val"))["ok"]

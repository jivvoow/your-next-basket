"""D-015 candidate-generation tests. Synthetic data only."""

import numpy as np
import pandas as pd

from ynb.recommend.candidates import history_candidates, pool_size_stats, popularity_new_candidates, union_pool


def H(rows):
    return pd.DataFrame(rows, columns=["user_id", "order_id", "order_number", "product_id"])


def test_history_candidates_top_h_by_m1_score():
    h = H([(1, 11, 1, 5), (1, 12, 2, 6), (1, 13, 3, 6), (1, 13, 3, 7)])
    all_ = history_candidates(h, pd.Index([1]), lam=0.8, top_h=None)
    assert all_["product_id"].tolist() == [6, 7, 5]  # 6 bought twice incl. latest, 7 latest, 5 oldest
    top2 = history_candidates(h, pd.Index([1]), lam=0.8, top_h=2)
    assert top2["product_id"].tolist() == [6, 7]
    assert all_.set_index("product_id").loc[5, "orders_since_last"] == 3


def test_popularity_new_candidates_skip_bought():
    h = H([(1, 11, 1, 1), (1, 11, 1, 3)])
    c = popularity_new_candidates(h, pd.Index([1, 2]), np.array([1, 2, 3, 4, 5]), p=2)
    assert c[c["user_id"] == 1]["product_id"].tolist() == [2, 4]
    assert c[c["user_id"] == 2]["product_id"].tolist() == [1, 2]


def test_union_pool_flags_overlap_and_stats():
    hist = pd.DataFrame({"user_id": [1, 1], "product_id": [10, 11]})
    cond = pd.DataFrame({"user_id": [1, 1, 2], "product_id": [20, 21, 20]})
    cos = pd.DataFrame({"user_id": [1, 2], "product_id": [21, 30]})
    pool = union_pool({"hist": hist, "cond": cond, "cos": cos})
    assert len(pool) == 6  # user 1: 10, 11, 20, 21 (21 from two sources, one row) ; user 2: 20, 30
    row = pool[(pool["user_id"] == 1) & (pool["product_id"] == 21)].iloc[0]
    assert row["in_cond"] and row["in_cos"] and not row["in_hist"] and not row["in_pop"]
    st = pool_size_stats(pool, pd.Index([1, 2, 3]))
    assert st["max"] == 4 and st["total_rows"] == len(pool) and st["mean"] == round(len(pool) / 3, 2)

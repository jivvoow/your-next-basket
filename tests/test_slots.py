"""Slot composition tests (D-018 experiment). Synthetic data only."""

import numpy as np
import pandas as pd

from ynb.evaluation.schema import validate_recs
from ynb.recommend.slots import compose_slots


def frame(rows):
    return pd.DataFrame(rows, columns=["user_id", "product_id", "score"])


def test_slots_order_counts_and_sources():
    rep = frame([(1, p, 10 - i) for i, p in enumerate(range(1, 12))])  # 11 past products
    new = frame([(1, p, 1 - i / 100) for i, p in enumerate(range(50, 60))])
    out = compose_slots(rep, new, pd.Index([1]), n_repeat=8, k=10, fallback_ranking=np.arange(100, 120), bought={1: set(range(1, 12))})
    validate_recs(out, pd.Index([1]), 10)
    assert out["product_id"].tolist() == [1, 2, 3, 4, 5, 6, 7, 8, 50, 51]
    assert out["source"].tolist() == ["personal"] * 8 + ["item_cf"] * 2


def test_short_history_gives_slots_to_new_then_fallback_without_bought():
    rep = frame([(2, 7, 3.0), (2, 8, 2.0)])  # only 2 past products
    new = frame([(2, 50, 0.9), (2, 51, 0.8), (2, 52, 0.7)])
    out = compose_slots(rep, new, pd.Index([2]), n_repeat=8, k=10, fallback_ranking=np.array([7, 8, 100, 101, 102, 103, 104, 105]), bought={2: {7, 8}})
    validate_recs(out, pd.Index([2]), 10)
    assert out["product_id"].tolist()[:5] == [7, 8, 50, 51, 52]
    fb = out[out["source"] == "popularity_fallback"]["product_id"].tolist()
    assert fb == [100, 101, 102, 103, 104] and not {7, 8} & set(fb)


def test_no_duplicates_and_ratio_variants():
    rep = frame([(1, p, 20 - p) for p in range(1, 15)])
    new = frame([(1, p, 1.0 / p) for p in range(30, 45)])
    for r in (7, 8, 9):
        out = compose_slots(rep, new, pd.Index([1]), r, 10, np.arange(100, 130), {1: set(range(1, 15))})
        validate_recs(out, pd.Index([1]), 10)
        assert (out["source"] == "personal").sum() == r and (out["source"] == "item_cf").sum() == 10 - r

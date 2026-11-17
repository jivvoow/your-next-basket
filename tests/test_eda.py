"""Phase 2-5 helper tests. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ynb.eda import (
    basket_matrix,
    concentration_shares,
    cooccurrence,
    cosine_from_cooccurrence,
    coverage,
    repeat_buyer_rate,
    top_n_excluding,
)


def test_concentration_shares():
    counts = pd.Series([50, 30, 10, 5, 5, 0, 0, 0, 0, 0])
    r = concentration_shares(counts, top_fracs=(0.1, 0.2))
    assert r["top_10pct_products_share"] == 0.5
    assert r["top_20pct_products_share"] == 0.8


def test_repeat_buyer_rate():
    h = pd.DataFrame({"product_id": [1, 1, 1, 2], "user_id": [7, 7, 8, 7], "order_id": [1, 2, 3, 1]})
    r = repeat_buyer_rate(h)
    assert r.loc[1, "buyers"] == 2 and r.loc[1, "repeat_buyer_rate"] == 0.5
    assert r.loc[2, "repeat_buyer_rate"] == 0.0


def test_cooccurrence_and_cosine():
    # order 1: A,B ; order 2: A,B ; order 3: A,C
    h = pd.DataFrame({"order_id": [1, 1, 2, 2, 3, 3], "product_id": [10, 20, 10, 20, 10, 30]})
    x, _ = basket_matrix(h, pd.Index([10, 20, 30]))
    c = cooccurrence(x).toarray()
    assert c[0, 0] == 3 and c[0, 1] == 2 and c[0, 2] == 1 and c[1, 2] == 0
    s = cosine_from_cooccurrence(cooccurrence(x)).toarray()
    assert s[0, 0] == 0
    assert s[0, 1] == pytest.approx(2 / np.sqrt(3 * 2))


def test_top_n_excluding_skips_excluded_and_zero():
    scores = np.array([[0.9, 0.5, 0.0, 0.7]])
    exclude = np.array([[True, False, False, False]])
    assert top_n_excluding(scores, exclude, 3).tolist() == [[3, 1, -1]]


def test_coverage():
    r = coverage({1: {10, 20}, 2: {30}}, {1: {10, 99}, 2: {30}, 3: set()})
    assert r["target_items"] == 3 and r["covered_items"] == 2
    assert r["micro_coverage"] == round(2 / 3, 4)
    assert r["macro_coverage"] == 0.75 and r["users"] == 2

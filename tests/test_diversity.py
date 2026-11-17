"""Diversity metric tests (D-019). Synthetic data only."""

import pandas as pd
import pytest

from ynb.evaluation.diversity import exposure_concentration, pairwise_jaccard, within_list_diversity


def recs(lists):
    return pd.DataFrame([(u, p) for u, ps in lists.items() for p in ps], columns=["user_id", "product_id"])


def test_identical_lists_have_jaccard_one_and_disjoint_zero():
    assert pairwise_jaccard(recs({1: [1, 2], 2: [1, 2], 3: [1, 2]}), n_pairs=50) == 1.0
    assert pairwise_jaccard(recs({1: [1, 2], 2: [3, 4]}), n_pairs=50) == 0.0


def test_exposure_concentration():
    r = recs({1: [1, 2], 2: [1, 3], 3: [1, 4]})
    assert exposure_concentration(r, top=1) == pytest.approx(3 / 6)
    assert exposure_concentration(r, top=10) == 1.0


def test_within_list_diversity():
    products = pd.DataFrame({"product_id": [1, 2, 3], "aisle_id": [10, 10, 11], "department_id": [5, 5, 5]})
    d = within_list_diversity(recs({1: [1, 2, 3], 2: [1, 2]}), products)
    assert d["mean_distinct_aisles_per_list"] == 1.5 and d["mean_distinct_departments_per_list"] == 1.0

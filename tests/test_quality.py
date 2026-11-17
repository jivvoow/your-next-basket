"""Phase 2-3 quality-check tests. Synthetic data only."""

import numpy as np
import pandas as pd

from ynb.data.quality import (
    basket_sizes,
    cart_order_contiguity,
    days_since_prior_distribution,
    placeholder_categories,
    product_name_hygiene,
    reordered_consistency,
)


def test_days_since_prior_detects_spike_at_max():
    orders = pd.DataFrame({"days_since_prior_order": [np.nan, 29, 30, 30, 30, 0]})
    r = days_since_prior_distribution(orders)
    assert r["null"] == 1 and r["non_null"] == 5
    assert r["ratio_30_to_29"] == 3.0
    assert r["share_at_30"] == 0.6
    assert r["non_integer_values"] == 0


def test_placeholder_categories():
    aisles = pd.DataFrame({"aisle_id": [1, 2], "aisle": ["fruit", " Missing "]})
    depts = pd.DataFrame({"department_id": [1, 2], "department": ["produce", "missing"]})
    products = pd.DataFrame({"product_id": [10, 11, 12], "aisle_id": [1, 2, 2], "department_id": [1, 2, 1]})
    r = placeholder_categories(products, aisles, depts)
    assert r["products_in_placeholder_aisle"] == 2
    assert r["products_in_placeholder_department"] == 1
    assert r["products_in_both"] == 1
    assert r["placeholder_product_ids"] == [11, 12]


def test_product_name_hygiene():
    p = pd.DataFrame({"product_name": ["Milk", "milk ", "Café", "", "Milk"]})
    r = product_name_hygiene(p)
    assert r["empty_names"] == 1
    assert r["leading_or_trailing_whitespace"] == 1
    assert r["exact_duplicate_names"] == 1
    assert r["duplicates_after_case_space_normalisation"] == 2
    assert r["non_ascii_names"] == 1


def test_basket_sizes_and_contiguity():
    op = pd.DataFrame({"order_id": [1, 1, 1, 2, 3, 3], "add_to_cart_order": [1, 2, 3, 1, 1, 3]})
    s = basket_sizes(op)
    assert s["orders"] == 3 and s["min"] == 1 and s["max"] == 3 and s["orders_size_1"] == 1
    assert cart_order_contiguity(op)["orders_not_contiguous"] == 1  # order 3: 1,3


def test_reordered_consistency_flags_mismatches():
    orders = pd.DataFrame({"order_id": [1, 2, 3], "user_id": [9, 9, 9], "order_number": [1, 2, 3]})
    prior = pd.DataFrame(
        {"order_id": [1, 2, 2], "product_id": [100, 100, 200], "reordered": [0, 1, 1]}  # 200 wrongly flagged
    )
    train = pd.DataFrame({"order_id": [3, 3], "product_id": [200, 300], "reordered": [1, 0]})
    r = reordered_consistency(orders, prior, train)
    assert r["prior"] == {"rows": 3, "agree": 2, "flag1_expected0": 1, "flag0_expected1": 0}
    assert r["train"] == {"rows": 2, "agree": 2, "flag1_expected0": 0, "flag0_expected1": 0}
    assert r["first_order_rows_flagged_reordered"] == 0


def test_product_subset_purchase_share():
    from ynb.data.quality import product_subset_purchase_share

    op = pd.DataFrame({"order_id": [1, 1, 2, 3], "product_id": [5, 6, 6, 7]})
    r = product_subset_purchase_share(op, [6])
    assert r == {"rows": 2, "row_share": 0.5, "orders_containing": 2, "order_share": round(2 / 3, 4)}

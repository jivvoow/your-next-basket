"""D-010 rule tests. Synthetic data only."""

import numpy as np
import pandas as pd

from ynb.data.rules import (
    UNKNOWN_CATEGORY,
    basket_size,
    capped_30,
    category_label,
    display_name,
    unknown_category_product_ids,
)


def test_capped_30_marks_only_the_cap_and_treats_first_order_as_zero():
    s = pd.Series([np.nan, 0, 29, 30, 30], dtype="float32")
    assert capped_30(s).tolist() == [0, 0, 0, 1, 1]
    assert str(capped_30(s).dtype) == "uint8"


def test_category_label_maps_placeholder_only():
    names = pd.Series(["fresh fruits", "missing", " Missing "])
    assert category_label(names).tolist() == ["fresh fruits", UNKNOWN_CATEGORY, UNKNOWN_CATEGORY]


def test_unknown_category_product_ids():
    aisles = pd.DataFrame({"aisle_id": [1, 100], "aisle": ["fruit", "missing"]})
    depts = pd.DataFrame({"department_id": [1, 21], "department": ["produce", "missing"]})
    products = pd.DataFrame({"product_id": [5, 6, 7], "aisle_id": [1, 100, 1], "department_id": [1, 21, 21]})
    assert unknown_category_product_ids(products, aisles, depts).tolist() == [6, 7]


def test_display_name_strips_without_merging():
    names = pd.Series(["Broccoli Bunch", "Broccoli  Bunch ", " Milk"])
    out = display_name(names)
    assert out.tolist() == ["Broccoli Bunch", "Broccoli  Bunch", "Milk"]  # inner spaces kept, no merge
    assert len(out) == len(names)


def test_rules_never_mutate_inputs():
    days = pd.Series([30.0, 1.0])
    names = pd.Series([" a ", "missing"])
    days_copy, names_copy = days.copy(), names.copy()
    capped_30(days)
    category_label(names)
    display_name(names)
    pd.testing.assert_series_equal(days, days_copy)
    pd.testing.assert_series_equal(names, names_copy)


def test_basket_size():
    op = pd.DataFrame({"order_id": [1, 1, 2], "product_id": [3, 4, 3]})
    assert basket_size(op).to_dict() == {1: 2, 2: 1}

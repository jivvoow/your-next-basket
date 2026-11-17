"""Tests for Phase 2-1 profiling logic. Synthetic data only — no Instacart rows."""

import numpy as np
import pandas as pd
import pytest

from ynb.data.profile import (
    check_test_orders_have_no_products,
    eval_set_structure,
    fk_coverage,
    key_uniqueness,
    order_link_structure,
    table_summary,
)
from ynb.data.raw import RawSchemaError, load_raw


@pytest.fixture
def orders():
    # user 1: 3 orders, last = train ; user 2: 2 orders, last = test
    return pd.DataFrame(
        {
            "order_id": [10, 11, 12, 20, 21],
            "user_id": [1, 1, 1, 2, 2],
            "eval_set": ["prior", "prior", "train", "prior", "test"],
            "order_number": [1, 2, 3, 1, 2],
            "order_dow": [0, 1, 2, 3, 4],
            "order_hour_of_day": [8, 9, 10, 11, 12],
            "days_since_prior_order": [np.nan, 7.0, 30.0, np.nan, 3.0],
        }
    )


def test_eval_set_structure_happy_path(orders):
    r = eval_set_structure(orders)
    assert r["users_total"] == 2
    assert r["users_by_target_eval_set"] == {"train": 1, "test": 1}
    assert r["users_with_exactly_one_non_prior_order"] == 2
    assert r["users_whose_last_order_is_non_prior"] == 2
    assert r["users_with_contiguous_order_numbers"] == 2
    assert r["days_since_prior_null_on_first_order"] == 2
    assert r["days_since_prior_null_on_other_orders"] == 0
    assert r["prior_orders_per_user_min"] == 1
    assert r["prior_orders_per_user_max"] == 2


def test_eval_set_structure_detects_gap_and_misplaced_target(orders):
    broken = orders.copy()
    broken.loc[broken["order_id"] == 12, "order_number"] = 5  # gap 1,2,5
    broken.loc[broken["order_id"] == 20, "eval_set"] = "test"  # user 2: two non-prior orders
    r = eval_set_structure(broken)
    assert r["users_with_contiguous_order_numbers"] == 1
    assert r["users_with_multiple_non_prior_orders"] == 1


def test_key_uniqueness_counts_duplicates():
    df = pd.DataFrame({"order_id": [1, 1, 2], "product_id": [5, 5, 5]})
    assert key_uniqueness(df, ["order_id", "product_id"]) == {
        "key": ["order_id", "product_id"],
        "duplicate_key_rows": 1,
        "unique": False,
    }


def test_fk_coverage_reports_missing_values():
    r = fk_coverage(pd.Series([1, 2, 3, 3]), pd.Series([1, 2]))
    assert r["child_distinct"] == 3
    assert r["missing_in_parent"] == 1
    assert r["missing_examples"] == [3]
    assert not r["ok"]


def test_order_link_structure(orders):
    op = pd.DataFrame({"order_id": [10, 11, 12, 99], "product_id": [1, 2, 3, 4]})
    r = order_link_structure(orders, op, "prior")
    assert r["orders_not_in_orders_csv"] == 1  # 99
    assert r["orders_with_other_eval_set"] == 1  # 12 is train
    assert r["prior_orders_without_products"] == 1  # 20 has no rows


def test_test_orders_must_have_no_products(orders):
    clean = pd.DataFrame({"order_id": [10, 12], "product_id": [1, 2]})
    leaked = pd.DataFrame({"order_id": [21], "product_id": [3]})
    assert check_test_orders_have_no_products(orders, clean)["ok"]
    assert check_test_orders_have_no_products(orders, clean, leaked)["product_rows_for_test_orders"] == 1


def test_table_summary_ranges_and_nulls(orders):
    s = table_summary(orders)
    assert s["rows"] == 5
    col = s["columns"]["days_since_prior_order"]
    assert col["nulls"] == 2 and col["min"] == 3.0 and col["max"] == 30.0
    assert s["columns"]["eval_set"]["max_len"] == 5


def test_load_raw_rejects_unexpected_columns(tmp_path):
    (tmp_path / "aisles.csv").write_text("aisle_id,name\n1,x\n", encoding="utf-8")
    with pytest.raises(RawSchemaError):
        load_raw("aisles", raw_dir=tmp_path)


def test_load_raw_missing_file(tmp_path):
    with pytest.raises(RawSchemaError):
        load_raw("orders", raw_dir=tmp_path)

"""Phase 2-1: structural profile of the raw tables.

Scope (structure only — no behavioural EDA here):
  * size, columns, dtypes, value ranges, nulls per column
  * key uniqueness and foreign-key coverage between tables
  * eval_set structure: which order is each user's "target" order

Every function takes DataFrames and returns plain dicts, so the logic can be
tested with tiny synthetic tables (tests/) without touching the real data.
"""

from __future__ import annotations

import pandas as pd


def table_summary(df: pd.DataFrame) -> dict:
    cols = {}
    for col in df.columns:
        s = df[col]
        info: dict = {"dtype": str(s.dtype), "nulls": int(s.isna().sum())}
        if pd.api.types.is_numeric_dtype(s):
            info["min"] = None if s.dropna().empty else float(s.min())
            info["max"] = None if s.dropna().empty else float(s.max())
            info["all_integer_valued"] = bool((s.dropna() % 1 == 0).all())
        else:
            lengths = s.dropna().astype(str).str.len()
            info["max_len"] = int(lengths.max()) if len(lengths) else 0
        info["n_unique"] = int(s.nunique(dropna=True))
        cols[col] = info
    return {
        "rows": int(len(df)),
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1024**2, 1),
        "columns": cols,
    }


def key_uniqueness(df: pd.DataFrame, key: list[str]) -> dict:
    dup = int(df.duplicated(subset=key).sum())
    return {"key": key, "duplicate_key_rows": dup, "unique": dup == 0}


def fk_coverage(child: pd.Series, parent: pd.Series) -> dict:
    """How many distinct child values are missing from the parent key set."""
    child_vals = pd.Index(child.dropna().unique())
    missing = child_vals.difference(pd.Index(parent.dropna().unique()))
    return {
        "child_distinct": int(len(child_vals)),
        "missing_in_parent": int(len(missing)),
        "ok": len(missing) == 0,
        "missing_examples": [int(x) for x in missing[:5]],
    }


def eval_set_structure(orders: pd.DataFrame) -> dict:
    """Checks the assumptions D-001 relies on.

    * each user has exactly one non-prior order (train or test)
    * that order is the user's last order (max order_number)
    * order_number runs 1..n without gaps
    * days_since_prior_order is null exactly on order_number == 1
    """
    o = orders
    counts = o["eval_set"].value_counts().to_dict()
    non_prior = o[o["eval_set"] != "prior"]
    per_user_non_prior = non_prior.groupby("user_id").size()
    users = o["user_id"].nunique()

    last_idx = o.groupby("user_id")["order_number"].idxmax()
    last_orders = o.loc[last_idx]
    last_is_non_prior = int((last_orders["eval_set"] != "prior").sum())

    g = o.groupby("user_id")["order_number"]
    contiguous = (g.max() == g.count()) & (g.min() == 1) & (g.nunique() == g.count())

    first = o["order_number"] == 1
    dsp_null = o["days_since_prior_order"].isna()

    prior_per_user = o[o["eval_set"] == "prior"].groupby("user_id").size()

    return {
        "orders_by_eval_set": {str(k): int(v) for k, v in counts.items()},
        "users_total": int(users),
        "users_by_target_eval_set": {
            str(k): int(v) for k, v in last_orders["eval_set"].value_counts().to_dict().items()
        },
        "users_with_exactly_one_non_prior_order": int((per_user_non_prior == 1).sum()),
        "users_with_multiple_non_prior_orders": int((per_user_non_prior > 1).sum()),
        "users_without_non_prior_order": int(users - per_user_non_prior.size),
        "users_whose_last_order_is_non_prior": last_is_non_prior,
        "users_with_contiguous_order_numbers": int(contiguous.sum()),
        "days_since_prior_null_on_first_order": int((first & dsp_null).sum()),
        "days_since_prior_null_on_other_orders": int((~first & dsp_null).sum()),
        "first_orders_with_value": int((first & ~dsp_null).sum()),
        "prior_orders_per_user_min": int(prior_per_user.min()),
        "prior_orders_per_user_max": int(prior_per_user.max()),
    }


def order_link_structure(orders: pd.DataFrame, op: pd.DataFrame, expected_eval_set: str) -> dict:
    """order_products__<set> rows must belong to orders with the matching eval_set."""
    sets = orders.set_index("order_id")["eval_set"]
    op_orders = pd.Index(op["order_id"].unique())
    matched = sets.reindex(op_orders)
    expected_orders = pd.Index(orders.loc[orders["eval_set"] == expected_eval_set, "order_id"])
    return {
        "distinct_orders_in_table": int(len(op_orders)),
        "orders_not_in_orders_csv": int(matched.isna().sum()),
        "orders_with_other_eval_set": int(((matched != expected_eval_set) & matched.notna()).sum()),
        f"{expected_eval_set}_orders_without_products": int(len(expected_orders.difference(op_orders))),
    }


def check_test_orders_have_no_products(orders: pd.DataFrame, *ops: pd.DataFrame) -> dict:
    test_ids = pd.Index(orders.loc[orders["eval_set"] == "test", "order_id"])
    leaked = sum(int(op["order_id"].isin(test_ids).sum()) for op in ops)
    return {"test_orders": int(len(test_ids)), "product_rows_for_test_orders": leaked, "ok": leaked == 0}


# Reference values from public descriptions of the dataset (NOT verified by us).
PUBLIC_DESCRIPTION = {
    "aisles.rows": 134,
    "departments.rows": 21,
    "products.rows": 49_688,
    "orders.rows": 3_421_083,
    "users_total": 206_209,
    "order_products__prior.rows": 32_434_489,
    "order_products__train.rows": 1_384_617,
    "users_target_train": 131_209,
    "users_target_test": 75_000,
}

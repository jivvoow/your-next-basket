"""Phase 2-3: data quality checks (full data).

Each check answers one question that later design decisions depend on, and
returns plain numbers. No cleaning happens here — handling rules are decided
afterwards (D-010) based on these results.
"""

from __future__ import annotations

import pandas as pd


def days_since_prior_distribution(orders: pd.DataFrame) -> dict:
    """Is 30 a cap? A cap shows up as a spike at the maximum value."""
    s = orders["days_since_prior_order"]
    vals = s.dropna()
    counts = vals.value_counts().sort_index()
    n = int(len(vals))
    c29 = int(counts.get(29.0, 0))
    c30 = int(counts.get(30.0, 0))
    return {
        "non_null": n,
        "null": int(s.isna().sum()),
        "non_integer_values": int((vals % 1 != 0).sum()),
        "min": float(vals.min()) if n else None,
        "max": float(vals.max()) if n else None,
        "count_by_value": {int(k): int(v) for k, v in counts.items()},
        "share_at_0": round(int(counts.get(0.0, 0)) / n, 4) if n else None,
        "share_at_30": round(c30 / n, 4) if n else None,
        "ratio_30_to_29": round(c30 / c29, 2) if c29 else None,
    }


def placeholder_categories(
    products: pd.DataFrame, aisles: pd.DataFrame, departments: pd.DataFrame, labels: tuple[str, ...] = ("missing",)
) -> dict:
    """Aisle/department rows whose *name* is a placeholder such as 'missing'."""
    norm = lambda s: s.astype(str).str.strip().str.lower()  # noqa: E731
    bad_aisles = aisles.loc[norm(aisles["aisle"]).isin(labels), ["aisle_id", "aisle"]]
    bad_depts = departments.loc[norm(departments["department"]).isin(labels), ["department_id", "department"]]
    in_bad_aisle = products["aisle_id"].isin(bad_aisles["aisle_id"])
    in_bad_dept = products["department_id"].isin(bad_depts["department_id"])
    return {
        "placeholder_aisles": bad_aisles.astype({"aisle_id": int}).to_dict("records"),
        "placeholder_departments": bad_depts.astype({"department_id": int}).to_dict("records"),
        "products_in_placeholder_aisle": int(in_bad_aisle.sum()),
        "products_in_placeholder_department": int(in_bad_dept.sum()),
        "products_in_both": int((in_bad_aisle & in_bad_dept).sum()),
        "placeholder_product_ids": [int(x) for x in products.loc[in_bad_aisle | in_bad_dept, "product_id"]],
    }


def product_name_hygiene(products: pd.DataFrame) -> dict:
    name = products["product_name"].astype(str)
    stripped = name.str.strip()
    lowered = stripped.str.lower().str.replace(r"\s+", " ", regex=True)
    return {
        "empty_names": int((stripped == "").sum()),
        "leading_or_trailing_whitespace": int((name != stripped).sum()),
        "exact_duplicate_names": int(name.duplicated().sum()),
        "duplicates_after_case_space_normalisation": int(lowered.duplicated().sum()),
        "non_ascii_names": int((~name.map(str.isascii)).sum()),
    }


def basket_sizes(op: pd.DataFrame) -> dict:
    sizes = op.groupby("order_id", observed=True).size()
    q = sizes.quantile([0.01, 0.5, 0.9, 0.99, 0.999]).to_dict()
    return {
        "orders": int(len(sizes)),
        "min": int(sizes.min()),
        "p01": float(q[0.01]),
        "median": float(q[0.5]),
        "p90": float(q[0.9]),
        "p99": float(q[0.99]),
        "p999": float(q[0.999]),
        "max": int(sizes.max()),
        "orders_size_1": int((sizes == 1).sum()),
        "orders_size_over_50": int((sizes > 50).sum()),
        "orders_size_over_100": int((sizes > 100).sum()),
    }


def cart_order_contiguity(op: pd.DataFrame) -> dict:
    """add_to_cart_order should run 1..n inside each order."""
    g = op.groupby("order_id", observed=True)["add_to_cart_order"]
    ok = (g.min() == 1) & (g.max() == g.count())
    return {"orders": int(ok.size), "orders_not_contiguous": int((~ok).sum())}


def reordered_consistency(orders: pd.DataFrame, prior: pd.DataFrame, train: pd.DataFrame) -> dict:
    """Compare Kaggle's `reordered` flag with a flag recomputed from history.

    expected_reordered = 1 if the same user bought the same product in an
    earlier order (smaller order_number), else 0.
    """
    keys = orders[["order_id", "user_id", "order_number"]]
    parts = []
    for name, op in (("prior", prior), ("train", train)):
        x = op[["order_id", "product_id", "reordered"]].merge(keys, on="order_id", how="left", validate="many_to_one")
        x["table"] = name
        parts.append(x)
    allp = pd.concat(parts, ignore_index=True)
    first = allp.groupby(["user_id", "product_id"], observed=True)["order_number"].transform("min")
    allp["expected"] = (allp["order_number"] > first).astype("uint8")

    out = {}
    for name, x in allp.groupby("table", observed=True):
        agree = x["reordered"] == x["expected"]
        out[name] = {
            "rows": int(len(x)),
            "agree": int(agree.sum()),
            "flag1_expected0": int(((x["reordered"] == 1) & (x["expected"] == 0)).sum()),
            "flag0_expected1": int(((x["reordered"] == 0) & (x["expected"] == 1)).sum()),
        }
    first_orders = allp["order_number"] == 1
    out["first_order_rows_flagged_reordered"] = int((first_orders & (allp["reordered"] == 1)).sum())
    return out


def product_subset_purchase_share(op: pd.DataFrame, product_ids: list[int]) -> dict:
    """How much of the purchase volume involves a given set of products."""
    hit = op["product_id"].isin(product_ids)
    orders_hit = op.loc[hit, "order_id"].nunique()
    return {
        "rows": int(hit.sum()),
        "row_share": round(float(hit.mean()), 4),
        "orders_containing": int(orders_hit),
        "order_share": round(orders_hit / op["order_id"].nunique(), 4),
    }

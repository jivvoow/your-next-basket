"""D-010 data handling rules, fixed in one place.

Every function here is *pure*: it takes columns and returns new columns.
Nothing modifies data/raw or data/interim; rules are applied when features,
evaluation segments or UI payloads are built.
"""

from __future__ import annotations

import pandas as pd

# ---------------------------------------------------------------- (1) interval cap

DAYS_SINCE_PRIOR_CAP = 30
"""`days_since_prior_order` is recorded in whole days 0..30. The value 30 is an
upper cap: it means "30 days *or more*", not exactly 30 days (Phase 2-3 found a
sharp spike at 30 relative to 29)."""


def capped_30(days_since_prior: pd.Series) -> pd.Series:
    """1 if the recorded interval equals the cap (30), else 0.

    Interpretation (keep this wording in docs/UI):
      capped_30 = 1  ->  the *recorded* value hit the cap; the true gap is at
                         least 30 days and may be much longer — unknown.
      capped_30 = 0  ->  recorded gap below 30 days, or no previous order (NaN).
    It is NOT a reliable "more than 30 days" indicator: a true gap of exactly
    30 days is also recorded as 30.
    """
    return (days_since_prior == DAYS_SINCE_PRIOR_CAP).astype("uint8")


# ---------------------------------------------------------------- (2) placeholder categories

PLACEHOLDER_CATEGORY_NAMES = frozenset({"missing"})
UNKNOWN_CATEGORY = "Unknown"
UNKNOWN_CATEGORY_DISPLAY_KO = "카테고리 정보 없음"


def _is_placeholder(names: pd.Series) -> pd.Series:
    return names.astype(str).str.strip().str.lower().isin(PLACEHOLDER_CATEGORY_NAMES)


def category_label(names: pd.Series) -> pd.Series:
    """Aisle/department name with placeholder values mapped to 'Unknown'."""
    return names.astype(str).where(~_is_placeholder(names), UNKNOWN_CATEGORY)


def unknown_category_product_ids(
    products: pd.DataFrame, aisles: pd.DataFrame, departments: pd.DataFrame
) -> pd.Index:
    """Products whose aisle or department is a placeholder. Kept in the data and
    in evaluation targets; used only to label them and to report a separate
    'Unknown-category' performance segment."""
    bad_aisles = aisles.loc[_is_placeholder(aisles["aisle"]), "aisle_id"]
    bad_depts = departments.loc[_is_placeholder(departments["department"]), "department_id"]
    mask = products["aisle_id"].isin(bad_aisles) | products["department_id"].isin(bad_depts)
    return pd.Index(products.loc[mask, "product_id"], name="product_id")


# ---------------------------------------------------------------- (3) product names


def display_name(product_name: pd.Series) -> pd.Series:
    """Display-only cleanup: strip leading/trailing whitespace.

    The original name is kept unchanged in data. Products whose names collide
    after normalisation are NOT merged — product_id stays the identity.
    """
    return product_name.astype(str).str.strip()


# ---------------------------------------------------------------- (4)(5) evaluation segments


def basket_size(op: pd.DataFrame) -> pd.Series:
    """Number of products per order (for basket-size segments; bins decided after EDA)."""
    return op.groupby("order_id", observed=True).size().rename("basket_size")

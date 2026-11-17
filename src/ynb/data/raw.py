"""Raw Instacart CSV access.

Phase 2-1 reads the files with pandas' inferred dtypes on purpose: we first
*observe* the real value ranges, and only then (Phase 2-2) choose compact dtypes.
This module only knows file names and the expected column lists.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DEFAULT_RAW_DIR = Path(__file__).resolve().parents[3] / "data" / "raw"

# table name -> (file name, expected columns in file order)
RAW_FILES: dict[str, tuple[str, list[str]]] = {
    "aisles": ("aisles.csv", ["aisle_id", "aisle"]),
    "departments": ("departments.csv", ["department_id", "department"]),
    "products": ("products.csv", ["product_id", "product_name", "aisle_id", "department_id"]),
    "orders": (
        "orders.csv",
        [
            "order_id",
            "user_id",
            "eval_set",
            "order_number",
            "order_dow",
            "order_hour_of_day",
            "days_since_prior_order",
        ],
    ),
    "order_products__prior": (
        "order_products__prior.csv",
        ["order_id", "product_id", "add_to_cart_order", "reordered"],
    ),
    "order_products__train": (
        "order_products__train.csv",
        ["order_id", "product_id", "add_to_cart_order", "reordered"],
    ),
}


class RawSchemaError(ValueError):
    """Raised when a raw file is missing or its columns differ from the expectation."""


def raw_path(name: str, raw_dir: Path | None = None) -> Path:
    if name not in RAW_FILES:
        raise KeyError(f"unknown raw table: {name}")
    return (raw_dir or DEFAULT_RAW_DIR) / RAW_FILES[name][0]


def load_raw(name: str, raw_dir: Path | None = None) -> pd.DataFrame:
    """Read one raw CSV unchanged (pandas-inferred dtypes) and check its columns."""
    path = raw_path(name, raw_dir)
    if not path.exists():
        raise RawSchemaError(f"missing raw file: {path}")
    df = pd.read_csv(path)
    expected = RAW_FILES[name][1]
    if list(df.columns) != expected:
        raise RawSchemaError(f"{name}: columns {list(df.columns)} != expected {expected}")
    return df

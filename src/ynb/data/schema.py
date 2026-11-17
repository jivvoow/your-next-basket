"""Compact dtypes for the interim (Parquet) layer — Phase 2-2.

Chosen from the value ranges observed in Phase 2-1 (reports/phase2/01_raw_profile.md),
but never trusted blindly: `ynb.data.convert.cast_lossless` re-checks every range
and fails loudly if a value would not fit.

Design choices
* IDs that are used as join keys (order_id, user_id, product_id) stay int32 in
  every table, so merges never compare mismatched integer types. product_id would
  fit uint16, but the saving (~2 bytes/row) is not worth join-type surprises.
* Small bounded codes (aisle/department ids, order_number, dow, hour,
  add_to_cart_order, reordered) use uint8.
* days_since_prior_order keeps NaN (first order) -> float32. Values are whole
  days 0..30, exactly representable in float32.
* eval_set has 3 values -> category (dictionary-encoded in Parquet).
"""

from __future__ import annotations

_ORDER_PRODUCTS = {
    "order_id": "int32",
    "product_id": "int32",
    "add_to_cart_order": "uint8",
    "reordered": "uint8",
}

COMPACT_DTYPES: dict[str, dict[str, str]] = {
    "aisles": {"aisle_id": "uint8", "aisle": "str"},
    "departments": {"department_id": "uint8", "department": "str"},
    "products": {
        "product_id": "int32",
        "product_name": "str",
        "aisle_id": "uint8",
        "department_id": "uint8",
    },
    "orders": {
        "order_id": "int32",
        "user_id": "int32",
        "eval_set": "category",
        "order_number": "uint8",
        "order_dow": "uint8",
        "order_hour_of_day": "uint8",
        "days_since_prior_order": "float32",
    },
    "order_products__prior": dict(_ORDER_PRODUCTS),
    "order_products__train": dict(_ORDER_PRODUCTS),
}

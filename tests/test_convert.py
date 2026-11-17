"""Phase 2-2 conversion tests. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ynb.data.convert import LossyCastError, cast_lossless, sha256_file, write_parquet_verified
from ynb.data.raw import RAW_FILES
from ynb.data.schema import COMPACT_DTYPES


def _orders():
    return pd.DataFrame(
        {
            "order_id": [1, 2, 3],
            "user_id": [7, 7, 7],
            "eval_set": ["prior", "prior", "train"],
            "order_number": [1, 2, 3],
            "order_dow": [0, 6, 3],
            "order_hour_of_day": [0, 23, 12],
            "days_since_prior_order": [np.nan, 30.0, 0.0],
        }
    )


def test_schema_covers_every_raw_table_and_column():
    assert set(COMPACT_DTYPES) == set(RAW_FILES)
    for name, (_, cols) in RAW_FILES.items():
        assert list(COMPACT_DTYPES[name]) == cols


def test_cast_lossless_compacts_and_preserves_values():
    df = _orders()
    out = cast_lossless(df, COMPACT_DTYPES["orders"])
    assert str(out["order_number"].dtype) == "uint8"
    assert str(out["eval_set"].dtype) == "category"
    assert out["days_since_prior_order"].isna().sum() == 1
    assert out.memory_usage(deep=True).sum() < df.memory_usage(deep=True).sum()


def test_cast_lossless_rejects_overflow():
    df = _orders()
    df.loc[0, "order_number"] = 256  # does not fit uint8
    with pytest.raises(LossyCastError, match="order_number"):
        cast_lossless(df, COMPACT_DTYPES["orders"])


def test_cast_lossless_rejects_negative_into_unsigned():
    df = _orders()
    df.loc[0, "order_dow"] = -1
    with pytest.raises(LossyCastError, match="order_dow"):
        cast_lossless(df, COMPACT_DTYPES["orders"])


def test_cast_lossless_rejects_nan_in_integer_target():
    df = pd.DataFrame({"aisle_id": [1.0, np.nan], "aisle": ["a", "b"]})
    with pytest.raises(LossyCastError, match="NaN"):
        cast_lossless(df, COMPACT_DTYPES["aisles"])


def test_cast_lossless_rejects_column_mismatch():
    with pytest.raises(ValueError):
        cast_lossless(pd.DataFrame({"x": [1]}), COMPACT_DTYPES["aisles"])


def test_parquet_round_trip_keeps_dtypes(tmp_path):
    compact = cast_lossless(_orders(), COMPACT_DTYPES["orders"])
    back = write_parquet_verified(compact, tmp_path / "orders.parquet")
    assert dict(back.dtypes.astype(str)) == dict(compact.dtypes.astype(str))


def test_sha256_file_is_stable(tmp_path):
    p = tmp_path / "f.csv"
    p.write_bytes(b"a,b\n1,2\n")
    assert sha256_file(p) == sha256_file(p)

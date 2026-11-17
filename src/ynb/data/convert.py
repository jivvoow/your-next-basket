"""Phase 2-2: lossless dtype compaction + Parquet round trip.

"Lossless" is checked, not assumed:
  1. before casting: every integer target column must be NaN-free, whole-valued
     and inside the target type's range
  2. after casting: the compact frame, cast back to the original dtypes, must equal
     the original frame exactly
  3. after writing: the Parquet file read back must equal the compact frame,
     including dtypes
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd


class LossyCastError(ValueError):
    """A column would lose information under the requested dtype."""


def _check_integer_fit(name: str, s: pd.Series, target: str) -> None:
    info = np.iinfo(np.dtype(target))
    if s.isna().any():
        raise LossyCastError(f"{name}: has NaN, cannot cast to {target}")
    if pd.api.types.is_float_dtype(s) and not (s % 1 == 0).all():
        raise LossyCastError(f"{name}: has fractional values, cannot cast to {target}")
    lo, hi = s.min(), s.max()
    if lo < info.min or hi > info.max:
        raise LossyCastError(f"{name}: range [{lo}, {hi}] outside {target} [{info.min}, {info.max}]")


def cast_lossless(df: pd.DataFrame, dtypes: dict[str, str]) -> pd.DataFrame:
    if list(df.columns) != list(dtypes):
        raise ValueError(f"columns {list(df.columns)} != schema {list(dtypes)}")
    out = {}
    for col, target in dtypes.items():
        s = df[col]
        if target in ("str", "category"):
            out[col] = s.astype(target)
            continue
        if np.issubdtype(np.dtype(target), np.integer):
            _check_integer_fit(col, s, target)
        out[col] = s.astype(target)
    compact = pd.DataFrame(out)
    assert_same_values(df, compact)
    return compact


def assert_same_values(original: pd.DataFrame, compact: pd.DataFrame) -> None:
    """Compact frame cast back to the original dtypes must equal the original."""
    restored = compact.astype({c: original[c].dtype for c in original.columns})
    try:
        pd.testing.assert_frame_equal(original.reset_index(drop=True), restored.reset_index(drop=True))
    except AssertionError as exc:  # re-raise with a clear type
        raise LossyCastError(f"values changed by casting: {exc}") from exc


def write_parquet_verified(compact: pd.DataFrame, path: Path, compression: str = "zstd") -> pd.DataFrame:
    path.parent.mkdir(parents=True, exist_ok=True)
    compact.to_parquet(path, engine="pyarrow", compression=compression, index=False)
    back = pd.read_parquet(path, engine="pyarrow")
    pd.testing.assert_frame_equal(compact.reset_index(drop=True), back, check_categorical=True)
    return back


def sha256_file(path: Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def memory_mb(df: pd.DataFrame) -> float:
    return round(df.memory_usage(deep=True).sum() / 1024**2, 1)

"""Read the interim Parquet layer produced by scripts/prepare_data.py (Phase 2-2)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DEFAULT_INTERIM_DIR = Path(__file__).resolve().parents[3] / "data" / "interim"


def load_interim(name: str, interim_dir: Path | None = None, columns: list[str] | None = None) -> pd.DataFrame:
    path = (interim_dir or DEFAULT_INTERIM_DIR) / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} — run scripts/prepare_data.py first")
    return pd.read_parquet(path, engine="pyarrow", columns=columns)

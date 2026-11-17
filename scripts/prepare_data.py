"""Phase 2-2: convert raw CSV -> compact Parquet (data/interim/), losslessly.

Usage:
    .venv/Scripts/python scripts/prepare_data.py

Reads data/raw/*.csv (never modified; SHA-256 recorded before and after),
writes data/interim/<table>.parquet + data/interim/_manifest.json,
and a local comparison report reports/phase2/02_parquet_conversion.{json,md}.
All outputs are git-ignored (D-004).
"""

from __future__ import annotations

import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow

from ynb.data.convert import cast_lossless, memory_mb, sha256_file, write_parquet_verified
from ynb.data.raw import RAW_FILES, load_raw, raw_path
from ynb.data.schema import COMPACT_DTYPES

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
REPORT_DIR = ROOT / "reports" / "phase2"
COMPRESSION = "zstd"


def mb(path: Path) -> float:
    return round(path.stat().st_size / 1024**2, 1)


def main() -> None:
    started = time.perf_counter()
    hashes_before = {name: sha256_file(raw_path(name)) for name in RAW_FILES}
    print("raw sha256 recorded", flush=True)

    tables = {}
    for name in RAW_FILES:
        src = raw_path(name)
        t = time.perf_counter()
        raw = load_raw(name)
        csv_read_s = time.perf_counter() - t

        t = time.perf_counter()
        compact = cast_lossless(raw, COMPACT_DTYPES[name])
        cast_s = time.perf_counter() - t

        dst = INTERIM / f"{name}.parquet"
        t = time.perf_counter()
        write_parquet_verified(compact, dst, compression=COMPRESSION)
        write_verify_s = time.perf_counter() - t

        t = time.perf_counter()
        back = pd.read_parquet(dst, engine="pyarrow")
        parquet_read_s = time.perf_counter() - t

        tables[name] = {
            "rows_csv": int(len(raw)),
            "rows_parquet": int(len(back)),
            "file_mb_csv": mb(src),
            "file_mb_parquet": mb(dst),
            "memory_mb_csv_default_dtypes": memory_mb(raw),
            "memory_mb_compact": memory_mb(compact),
            "memory_mb_parquet_read": memory_mb(back),
            "seconds_csv_read": round(csv_read_s, 2),
            "seconds_cast": round(cast_s, 2),
            "seconds_parquet_write_and_verify": round(write_verify_s, 2),
            "seconds_parquet_read": round(parquet_read_s, 2),
            "dtypes_csv": {c: str(t) for c, t in raw.dtypes.items()},
            "dtypes_parquet": {c: str(t) for c, t in back.dtypes.items()},
        }
        r = tables[name]
        print(
            f"{name:24s} rows {r['rows_csv']:>11,} -> {r['rows_parquet']:>11,} | "
            f"file {r['file_mb_csv']:>6} -> {r['file_mb_parquet']:>6} MB | "
            f"mem {r['memory_mb_csv_default_dtypes']:>6} -> {r['memory_mb_parquet_read']:>6} MB | "
            f"read {r['seconds_csv_read']:>5}s -> {r['seconds_parquet_read']:>5}s",
            flush=True,
        )
        del raw, compact, back

    hashes_after = {name: sha256_file(raw_path(name)) for name in RAW_FILES}
    raw_unchanged = hashes_before == hashes_after
    if not raw_unchanged:
        raise RuntimeError("raw CSV hash changed during conversion — investigate before using outputs")

    versions = {"python": sys.version.split()[0], "pandas": pd.__version__, "pyarrow": pyarrow.__version__}
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": "scripts/prepare_data.py",
        "compression": COMPRESSION,
        "versions": versions,
        "sources": {n: {"file": RAW_FILES[n][0], "sha256": hashes_before[n]} for n in RAW_FILES},
        "schema": COMPACT_DTYPES,
        "rows": {n: tables[n]["rows_parquet"] for n in RAW_FILES},
    }
    (INTERIM / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    totals = {
        k: round(sum(t[k] for t in tables.values()), 2)
        for k in (
            "file_mb_csv",
            "file_mb_parquet",
            "memory_mb_csv_default_dtypes",
            "memory_mb_parquet_read",
            "seconds_csv_read",
            "seconds_parquet_read",
        )
    }
    report = {
        "generated_at": manifest["created_at"],
        "environment": {**versions, "os": platform.platform()},
        "runtime_seconds_total": round(time.perf_counter() - started, 1),
        "raw_unchanged_sha256": raw_unchanged,
        "lossless_checks": "cast_lossless + parquet round-trip assert_frame_equal passed for all tables",
        "tables": tables,
        "totals": totals,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "02_parquet_conversion.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (REPORT_DIR / "02_parquet_conversion.md").write_text(render_markdown(report), encoding="utf-8")
    print(f"raw unchanged: {raw_unchanged} | total {report['runtime_seconds_total']}s")
    print(json.dumps(totals, indent=2))


def render_markdown(r: dict) -> str:
    L = [
        "# 02 Parquet conversion (Phase 2-2)",
        "",
        f"- generated {r['generated_at']} · total {r['runtime_seconds_total']}s · "
        f"pandas {r['environment']['pandas']} · pyarrow {r['environment']['pyarrow']}",
        f"- raw CSV unchanged (SHA-256 before = after): **{r['raw_unchanged_sha256']}**",
        f"- {r['lossless_checks']}",
        "- **로컬 전용 (D-004)**",
        "",
        "| table | rows csv → parquet | file MB csv → parquet | memory MB default → compact | read s csv → parquet | cast s | write+verify s |",
        "|---|---|---|---|---|---:|---:|",
    ]
    for n, t in r["tables"].items():
        L.append(
            f"| {n} | {t['rows_csv']:,} → {t['rows_parquet']:,} | {t['file_mb_csv']} → {t['file_mb_parquet']} | "
            f"{t['memory_mb_csv_default_dtypes']} → {t['memory_mb_parquet_read']} | "
            f"{t['seconds_csv_read']} → {t['seconds_parquet_read']} | {t['seconds_cast']} | {t['seconds_parquet_write_and_verify']} |"
        )
    tt = r["totals"]
    L.append(
        f"| **total** | | {tt['file_mb_csv']} → {tt['file_mb_parquet']} | "
        f"{tt['memory_mb_csv_default_dtypes']} → {tt['memory_mb_parquet_read']} | "
        f"{tt['seconds_csv_read']} → {tt['seconds_parquet_read']} | | |"
    )
    L += ["", "## dtypes", "| table.column | csv (pandas default) | parquet |", "|---|---|---|"]
    for n, t in r["tables"].items():
        for c in t["dtypes_csv"]:
            L.append(f"| {n}.{c} | {t['dtypes_csv'][c]} | {t['dtypes_parquet'][c]} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()

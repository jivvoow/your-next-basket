"""Phase 4-1: export web-demo artifacts.

Usage: .venv/Scripts/python -u scripts/export_serving.py --dataset synthetic

Only `synthetic` is supported for public artifacts (D-011). Real-data exports are
not implemented in this phase and could never be written to the public folder.
The run is guarded like Phase 4-0: real-data default paths are blocked and every
Python-level file open under data/ outside data/synthetic/ fails the export.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA, SYN = (ROOT / "data").resolve(), (ROOT / "data" / "synthetic").resolve()
OPENED: list[str] = []


def _audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, Path)):
        try:
            p = Path(args[0]).resolve()
        except Exception:
            return
        if DATA in p.parents:
            OPENED.append(str(p))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, choices=["synthetic"])
    ap.parse_args()
    sys.addaudithook(_audit)
    import ynb.data.interim as interim_mod
    import ynb.data.raw as raw_mod

    raw_mod.DEFAULT_RAW_DIR = interim_mod.DEFAULT_INTERIM_DIR = ROOT / "__real_data_blocked__"
    from ynb.serving.export import export_synthetic

    info = export_synthetic()
    outside = sorted({p for p in OPENED if SYN not in Path(p).parents})
    info["real_data_access_ok"] = not outside
    print(json.dumps(info, ensure_ascii=False, indent=1))
    if outside:
        raise SystemExit(f"REAL DATA ACCESSED: {outside}")


if __name__ == "__main__":
    main()

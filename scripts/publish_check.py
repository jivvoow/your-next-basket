"""Phase 4-2: publication gate for the web demo (D-011, D-004).

  python scripts/publish_check.py verify [DIR]   # default artifacts/serving/synthetic
  python scripts/publish_check.py stage          # verify -> copy into frontend/public/data -> verify copy

Exit code != 0 blocks the frontend build (wired as npm `prebuild` in Phase 4-5).
Checks: manifest present/complete, dataset == synthetic everywhere, file hashes,
record model_version == manifest, no stray/non-JSON files, product names == the
frozen synthetic-v1 catalog. Only the synthetic artifact directory can be staged.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "artifacts" / "serving" / "synthetic"
DEST = ROOT / "frontend" / "public" / "data"


def catalog_names() -> dict[int, str]:
    from ynb.synthetic.catalog import build_catalog
    from ynb.synthetic.generate import load_config

    cat = build_catalog(load_config()["catalog"]["n_products"])
    return dict(zip(cat.products["product_id"].astype(int), cat.products["product_name"]))


def verify(d: Path) -> None:
    from ynb.serving.manifest import verify_public_dir

    m = verify_public_dir(d, expected_catalog_names=catalog_names())
    print(f"OK {d} — dataset={m.dataset} {m.dataset_version}, models={ {k: v.model_version for k, v in m.models.items()} }")


def stage() -> None:
    if SRC.resolve() != (ROOT / "artifacts" / "serving" / "synthetic").resolve():
        raise SystemExit("only artifacts/serving/synthetic can be staged")
    verify(SRC)
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    for p in SRC.iterdir():
        shutil.copy2(p, DEST / p.name)
    verify(DEST)


if __name__ == "__main__":
    from ynb.serving.manifest import PublishGateError

    try:
        if sys.argv[1] == "verify":
            verify(Path(sys.argv[2]) if len(sys.argv) > 2 else SRC)
        elif sys.argv[1] == "stage":
            stage()
        else:
            raise SystemExit("usage: publish_check.py verify [DIR] | stage")
    except PublishGateError as e:
        print(f"BLOCKED: {e}", file=sys.stderr)
        sys.exit(2)

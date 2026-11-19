"""Build the upload directory for the Vercel measurement deploy (D-030 A ①) and check it before anything is sent.

    .venv/Scripts/python server/tools/build_deploy.py [--out .deploy/api-spike] [--region icn1]

The directory holds ONLY an allowlist: the server code, the `src/ynb` modules the server actually imports, the
synthetic server bundle, requirements, `.python-version` and `vercel.json`. The checks (any failure -> exit 1, the
directory is removed so it cannot be deployed by mistake):

1. file set == allowlist (nothing else, no dot-files except the three config files)
2. the bundle loads with the server's own verifier (synthetic flag, exact file set, SHA-256) — `load_bundle`
3. every product name in the bundle is a product of the public synthetic catalog (frontend/public/data/products.json)
4. the bundle's customers are exactly the 24 public synthetic demo customers (D01..D24)
5. no file contains secret-like strings (token / key patterns) or paths into data/, reports/, artifacts/ other than
   the synthetic bundle
6. no file is larger than 1 MB and the total is printed with each file's SHA-256 (written to upload-manifest.json
   OUTSIDE the upload directory)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

BUNDLE = "artifacts/serving/synthetic_server"
CODE = [
    "server/__init__.py",
    "server/app.py",
    "src/ynb/__init__.py",
    "src/ynb/evaluation/__init__.py",
    "src/ynb/evaluation/schema.py",
    "src/ynb/models/__init__.py",
    "src/ynb/models/explain.py",
    "src/ynb/models/explain_m3.py",
    "src/ynb/models/m0_popularity.py",
    "src/ynb/models/m1_personal.py",
    "src/ynb/models/m2_itemcf.py",
    "src/ynb/recommend/__init__.py",
    "src/ynb/recommend/fallback.py",
    "src/ynb/recommend/popularity.py",
    "src/ynb/serving/__init__.py",
    "src/ynb/serving/live.py",
    "src/ynb/serving/schema.py",
    "src/ynb/serving/verify_reasons.py",
    f"{BUNDLE}/server_bundle.json",
    f"{BUNDLE}/server_bundle.npz",
    f"{BUNDLE}/server_manifest.json",
]
GENERATED = ["main.py", "requirements.txt", ".python-version", "vercel.json", ".vercelignore"]
MAIN = '''"""Vercel entry point (FastAPI zero-config): re-exports the Phase 5 server app. Synthetic data only."""
from server.app import app  # noqa: F401
'''
SECRET = re.compile(r"(?i)(api[_-]?key|secret|passw(or)?d|bearer\s+[a-z0-9]|vercel_[a-z_]*token|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY)")
DATA_PATH = re.compile(r"(?<![\w/])(data/raw|data/processed|reports/|artifacts/(?!serving/synthetic_server))")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def fail(out: Path, msg: str) -> None:
    shutil.rmtree(out, ignore_errors=True)
    sys.exit(f"BLOCKED: {msg} (upload directory removed)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / ".deploy" / "api-spike"))
    ap.add_argument("--region", default="icn1")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if ROOT not in out.parents:
        sys.exit("--out must be inside the repository (.deploy/ is git-ignored)")
    keep_link = (out / ".vercel").exists()
    link = None
    if keep_link:  # keep the project link across rebuilds (it only holds project/org ids)
        link = Path(str(out) + ".vercel-link")
        shutil.rmtree(link, ignore_errors=True)
        shutil.copytree(out / ".vercel", link)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    for rel in CODE:
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dst)
    (out / "main.py").write_text(MAIN, encoding="utf-8")
    reqs = [ln for ln in (ROOT / "server" / "requirements.txt").read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    reqs = [r for r in reqs if not r.startswith("uvicorn")]  # Vercel runs the ASGI app itself
    (out / "requirements.txt").write_text("\n".join(reqs) + "\n", encoding="utf-8")
    (out / ".python-version").write_text("3.12\n", encoding="utf-8")
    (out / "vercel.json").write_text(json.dumps({"$schema": "https://openapi.vercel.sh/vercel.json", "framework": "fastapi", "regions": [a.region]}, indent=2) + "\n", encoding="utf-8")
    (out / ".vercelignore").write_text(".vercel\n.env*\n__pycache__/\n*.pyc\n", encoding="utf-8")

    # 1. exact file set
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    want = sorted(CODE + GENERATED)
    if files != want:
        fail(out, f"file set differs from the allowlist: extra={sorted(set(files) - set(want))} missing={sorted(set(want) - set(files))}")

    # 2. bundle verifies with the server's own loader
    from ynb.serving.live import BundleError, load_bundle

    try:
        core, history, man = load_bundle(out / BUNDLE)
    except BundleError as e:
        fail(out, f"bundle does not verify: {e}")
    if man.get("dataset") != "synthetic":
        fail(out, "bundle is not synthetic")

    # 3 + 4. bundle content belongs to the public synthetic demo
    pub = ROOT / "frontend" / "public" / "data"
    products = json.loads((pub / "products.json").read_text(encoding="utf-8"))
    plist = products["products"] if isinstance(products, dict) else products
    pub_names = {str(p["product_id"]): p["name"] for p in plist}
    bundle = json.loads((out / BUNDLE / "server_bundle.json").read_text(encoding="utf-8"))
    bad = [k for k, v in bundle["names"].items() if pub_names.get(str(k)) != v]
    if bad:
        fail(out, f"{len(bad)} bundle product names are not in the public synthetic catalog")
    customers = json.loads((pub / "customers.json").read_text(encoding="utf-8"))
    clist = customers["customers"] if isinstance(customers, dict) else customers
    if sorted(bundle["customers"]) != sorted(c["demo_id"] for c in clist):
        fail(out, "bundle customers are not the public synthetic demo customers")

    # 5. text scan
    for rel in files:
        p = out / rel
        if p.suffix == ".npz":
            continue
        t = p.read_text(encoding="utf-8")
        if SECRET.search(t):
            fail(out, f"secret-like string in {rel}: {SECRET.search(t).group(0)!r}")
        if DATA_PATH.search(t):
            fail(out, f"reference to a non-public data path in {rel}: {DATA_PATH.search(t).group(0)!r}")

    # 6. sizes + manifest (outside the upload dir)
    rows = [{"path": r, "bytes": (out / r).stat().st_size, "sha256": sha(out / r)} for r in files]
    big = [r["path"] for r in rows if r["bytes"] > 1_000_000]
    if big:
        fail(out, f"file over 1 MB: {big}")
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    report = {"region": a.region, "commit": commit, "dataset": "synthetic", "dataset_version": man["dataset_version"],
              "model_versions": core.versions, "n_customers": len(history), "n_files": len(rows),
              "total_bytes": sum(r["bytes"] for r in rows), "files": rows}
    (out.parent / f"{out.name}.upload-manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if link:
        shutil.copytree(link, out / ".vercel")
        shutil.rmtree(link, ignore_errors=True)
    print(f"OK  {len(rows)} files, {report['total_bytes'] / 1024:.0f} KB, region {a.region}, synthetic {man['dataset_version']}, {len(history)} customers")
    for r in rows:
        print(f"  {r['bytes']:>8}  {r['sha256'][:12]}  {r['path']}")


if __name__ == "__main__":
    main()

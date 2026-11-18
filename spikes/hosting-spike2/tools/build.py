"""Assemble the two deployable spike apps (build/m1, build/m3) and check that nothing real is inside.

  .venv/Scripts/python tools/build.py

Each build = app/main.py + MODE + vendored `ynb` CODE (src/ynb, no data) + dummy artifacts + requirements.
Safety check (fails the build): only dummy artifacts, no csv/parquet, no file identical to a real model
or serving artifact under ../../artifacts, no .env/.vercel.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
BUILD = HERE / "build"
DUMMY = BUILD / "_dummy"
REQ = {
    "m1": ["fastapi==0.163.1", "numpy==2.5.5", "pandas==3.1.1"],
    "m3": ["fastapi==0.163.1", "numpy==2.5.5", "pandas==3.1.1", "scipy==1.18.1", "lightgbm==4.7.0"],
}
FILES = {
    "m1": ["popularity.npz", "req_history.npz", "req_orders.npz", "MANIFEST.json"],
    "m3": ["popularity.npz", "req_history.npz", "req_orders.npz", "MANIFEST.json", "m3_dummy.txt", "cf_conditional.npz", "cf_products.npz",
           "product_stats.npz", "product_dow.npz", "product_hour.npz"],
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def libgomp_src() -> None:
    import zipfile

    target = BUILD / "_wheels" / "libgomp.so.1"
    if target.exists():
        return
    (BUILD / "_wheels").mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "scikit-learn==1.7.2", "--only-binary=:all:", "--platform", "manylinux_2_17_x86_64",
                    "--python-version", "3.12", "--no-deps", "-d", str(BUILD / "_wheels"), "-q"], check=True)
    whl = next((BUILD / "_wheels").glob("scikit_learn-*.whl"))
    with zipfile.ZipFile(whl) as z:
        name = next(n for n in z.namelist() if "libgomp" in n)
        target.write_bytes(z.read(name))


def main() -> None:
    if not DUMMY.exists():
        subprocess.run([sys.executable, str(HERE / "tools" / "make_dummy.py"), str(DUMMY)], check=True)
    real = {sha(p) for p in (REPO / "artifacts").rglob("*") if p.is_file()}
    sizes = {}
    for mode in ("m1", "m3"):
        out = BUILD / mode
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        shutil.copy2(HERE / "app" / "main.py", out / "main.py")
        (out / "MODE").write_text(mode)
        shutil.copytree(REPO / "src" / "ynb", out / "ynb", ignore=shutil.ignore_patterns("__pycache__"))
        (out / "dummy").mkdir()
        for f in FILES[mode]:
            shutil.copy2(DUMMY / f, out / "dummy" / f)
        if mode == "m3":
            # Vercel's Python runtime has no libgomp.so.1, which LightGBM's Linux wheel needs (observed: import fails).
            # /var/task/lib is on the runtime's library path, so ship the OpenMP runtime there. Taken from the
            # scikit-learn manylinux wheel, which vendors it (GPL with the GCC runtime library exception).
            libgomp_src()
            (out / "lib").mkdir()
            shutil.copy2(BUILD / "_wheels" / "libgomp.so.1", out / "lib" / "libgomp.so.1")
        (out / "requirements.txt").write_text("\n".join(REQ[mode]) + "\n")
        (out / ".python-version").write_text("3.12\n")
        (out / ".vercelignore").write_text("__pycache__/\n.vercel/\n.env*\n")
        bad = [str(p.relative_to(out)) for p in out.rglob("*") if p.is_file() and (p.suffix in (".csv", ".parquet", ".zip") or p.name.startswith(".env") or sha(p) in real)]
        if bad:
            raise SystemExit(f"BLOCKED {mode}: real-looking or forbidden files {bad}")
        if not json.loads((out / "dummy" / "MANIFEST.json").read_text(encoding="utf-8"))["dummy"]:
            raise SystemExit("BLOCKED: manifest is not marked dummy")
        sizes[mode] = {"source_bytes": sum(p.stat().st_size for p in out.rglob("*") if p.is_file()),
                       "dummy_artifact_bytes": sum((out / "dummy" / f).stat().st_size for f in FILES[mode])}
    print(json.dumps(sizes, indent=1))


if __name__ == "__main__":
    main()

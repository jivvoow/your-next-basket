"""Phase 5: FastAPI server for the web demo (D-018 option A). Synthetic data only (D-011).

    GET /api/health                      -> status, dataset, model versions, startup timings, memory
    GET /api/recommendations/{demo_id}   -> LIVE M1 + M0 (repeat) and M2 cosine (discovery) for one demo customer

M1 and M2 are computed at request time from the customer's synthetic history with the project's own model code
(`ynb.serving.live` — the same functions the export uses for the PRECOMPUTED snapshot). M3-B is not served here:
the browser keeps using the precomputed, manifest-verified M3-B records. LightGBM is never imported.

The server loads only `artifacts/serving/synthetic_server/` (or $YNB_BUNDLE_DIR), verified by SHA-256 against its
manifest and required to be synthetic. If that fails, every endpoint answers 503 and the browser keeps the
precomputed lists (docs/build-and-release.md §6).

Run locally:  .venv/Scripts/python -m uvicorn server.app:app --port 8000
"""

from __future__ import annotations

import os
import re
import sys
import time
import uuid
from pathlib import Path

_T0 = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from fastapi import FastAPI, Response  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from ynb.serving.live import BundleError, load_bundle  # noqa: E402  (imports numpy, pandas, scipy)

IMPORT_MS = round((time.perf_counter() - _T0) * 1000, 1)

BUNDLE_DIR = Path(os.environ.get("YNB_BUNDLE_DIR", ROOT / "artifacts" / "serving" / "synthetic_server"))
ORIGINS = [o.strip() for o in os.environ.get("YNB_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:4173,http://localhost:4180").split(",") if o.strip()]
DEMO_ID = re.compile(r"^D\d{2}$")

_t = time.perf_counter()
try:
    CORE, HISTORY, BUNDLE_MANIFEST = load_bundle(BUNDLE_DIR)
    BUNDLE_ERROR: str | None = None
except (BundleError, OSError, ValueError, KeyError) as e:  # never crash at import: answer 503 instead
    CORE, HISTORY, BUNDLE_MANIFEST, BUNDLE_ERROR = None, {}, {}, f"{type(e).__name__}: {e}"
LOAD_MS = round((time.perf_counter() - _t) * 1000, 1)
INSTANCE = uuid.uuid4().hex[:8]


def rss_mb() -> float | None:
    try:
        st = Path("/proc/self/status").read_text()
        return round(int(next(x for x in st.splitlines() if x.startswith("VmRSS:")).split()[1]) / 1024, 1)
    except Exception:
        try:
            import psutil

            return round(psutil.Process().memory_info().rss / 1024**2, 1)
        except Exception:
            return None


app = FastAPI(title="Your Next Basket demo API", version="1", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET"], allow_headers=[], max_age=600)


def _unavailable() -> JSONResponse:
    return JSONResponse({"error": "bundle_unavailable"}, status_code=503, headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health(response: Response):
    response.headers["Cache-Control"] = "no-store"
    if CORE is None:
        return JSONResponse({"status": "error", "error": "bundle_unavailable"}, status_code=503, headers={"Cache-Control": "no-store"})
    return {"status": "ok", "dataset": "synthetic", "dataset_version": BUNDLE_MANIFEST["dataset_version"], "model_versions": CORE.versions,
            "instance": INSTANCE, "startup_ms": {"import": IMPORT_MS, "load": LOAD_MS}, "memory_mb": rss_mb(),
            "region": os.environ.get("VERCEL_REGION")}


@app.get("/api/recommendations/{demo_id}")
def recommendations(demo_id: str, response: Response):
    if CORE is None:
        return _unavailable()
    if not DEMO_ID.match(demo_id) or demo_id not in HISTORY:
        return JSONResponse({"error": "unknown_customer"}, status_code=404, headers={"Cache-Control": "no-store"})
    h = HISTORY[demo_id]
    t = time.perf_counter()
    m1 = CORE.m1_items(h, 1, "LIVE")
    t1 = time.perf_counter()
    m0 = CORE.m0_items("LIVE", 1)
    t0 = time.perf_counter()
    m2 = CORE.m2_items(h, 1, "LIVE")
    t2 = time.perf_counter()
    timing = {"m1": round((t1 - t) * 1000, 2), "m0": round((t0 - t1) * 1000, 2), "m2": round((t2 - t0) * 1000, 2)}
    response.headers["Cache-Control"] = "no-store"
    response.headers["Server-Timing"] = ", ".join(f"{k};dur={v}" for k, v in timing.items())
    return {"dataset": "synthetic", "demo_id": demo_id, "instance": INSTANCE, "timing_ms": timing,
            "repeat": {"M1": [x.model_dump() for x in m1], "M0": [x.model_dump() for x in m0]},
            "discovery": {"M2_cosine": [x.model_dump() for x in m2]}}

"""Hosting spike 2 (Phase 3-11): M1 vs M3-B serving cost with DUMMY artifacts only.

The serving code path is the project's real one (vendored `ynb` package: score_history /
features_from_history / ItemCF.top_n / LightGBM predict); every artifact is random data with the
final model's SHAPES (tools/make_dummy.py). Responses carry source="dummy". No Instacart data.

MODE file (m1 | m3) decides what is imported and loaded, so cold start and memory are measured per model.
"""

from __future__ import annotations

import os
import platform
import sys
import time
import uuid
from pathlib import Path

_T0 = time.perf_counter()
HERE = Path(__file__).resolve().parent
MODE = (HERE / "MODE").read_text().strip()
D = HERE / "dummy"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

sys.path.insert(0, str(HERE))
from ynb.models.m1_personal import PersonalModel  # noqa: E402

if MODE == "m3":
    import lightgbm as lgb  # noqa: E402
    import scipy.sparse as sp  # noqa: E402

    from ynb.features.m3_features import features_from_history  # noqa: E402
    from ynb.models.m2_itemcf import ItemCF  # noqa: E402
IMPORT_MS = (time.perf_counter() - _T0) * 1000


def rss_mb() -> tuple[float | None, float | None]:
    try:
        st = Path("/proc/self/status").read_text()
        g = lambda k: int(next(l for l in st.splitlines() if l.startswith(k)).split()[1]) / 1024  # noqa: E731,E741
        return round(g("VmRSS:"), 1), round(g("VmHWM:"), 1)
    except Exception:
        try:
            import psutil

            m = psutil.Process().memory_info()
            return round(m.rss / 1024**2, 1), round(getattr(m, "peak_wset", m.rss) / 1024**2, 1)
        except Exception:
            return None, None


_t = time.perf_counter()
z = np.load(D / "popularity.npz")
RANKING = z["top2000"]
h = np.load(D / "req_history.npz")
HIST = pd.DataFrame({k: h[k] for k in h.files})
o = np.load(D / "req_orders.npz")
ORD = pd.DataFrame({k: o[k] for k in o.files})
HIST_BY_USER = {u: g.reset_index(drop=True) for u, g in HIST.groupby("user_id")}
ORD_BY_USER = {u: g.reset_index(drop=True) for u, g in ORD.groupby("user_id")}
M1 = PersonalModel(0.8)
if MODE == "m3":
    BOOSTER = lgb.Booster(model_file=str(D / "m3_dummy.txt"))
    COLS = BOOSTER.feature_name()
    CF = ItemCF("conditional", 30, 100)
    CF.S = sp.load_npz(D / "cf_conditional.npz").tocsr()
    CF.products = pd.Index(np.load(D / "cf_products.npz")["product_id"], name="product_id")
    ps = np.load(D / "product_stats.npz")
    PSTATS = pd.DataFrame({k: ps[k] for k in ps.files if k != "product_id"}, index=pd.Index(ps["product_id"], name="product_id"))
    dw = np.load(D / "product_dow.npz")
    P_DOW = pd.Series(dw["share"], index=pd.MultiIndex.from_arrays([dw["product_id"], dw["order_dow"]], names=["product_id", "order_dow"]), name="share")
    hr = np.load(D / "product_hour.npz")
    P_HOUR = pd.Series(hr["share"], index=pd.MultiIndex.from_arrays([hr["product_id"], hr["hb"]], names=["product_id", "hb"]), name="share")
LOAD_MS = (time.perf_counter() - _t) * 1000
INSTANCE_ID = uuid.uuid4().hex[:8]
BOOT = time.time()
_N = 0

app = FastAPI(title="ynb hosting spike 2 (dummy)")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["Content-Type"])


@app.middleware("http")
async def count(request: Request, call_next):
    global _N
    _N += 1
    return await call_next(request)


def env() -> dict:
    rss, hwm = rss_mb()
    return {"mode": MODE, "instance_id": INSTANCE_ID, "request_index": _N, "uptime_s": round(time.time() - BOOT, 2),
            "import_ms": round(IMPORT_MS, 1), "artifact_load_ms": round(LOAD_MS, 1), "rss_mb": rss, "peak_rss_mb": hwm,
            "platform": "vercel" if os.environ.get("VERCEL") else "local", "region": os.environ.get("VERCEL_REGION"),
            "python": platform.python_version(), "source": "dummy"}


@app.get("/health")
def health() -> dict:
    return env()


@app.get("/api/recs")
def recs(u: int = 1) -> dict:
    u = (u - 1) % len(HIST_BY_USER) + 1
    hist, idx = HIST_BY_USER[u], pd.Index([u])
    t = time.perf_counter()
    if MODE == "m1":
        out = M1.recommend(hist, idx, RANKING, 10)["product_id"].tolist()
        n_cand = int(hist["product_id"].nunique())
    else:
        f = features_from_history(hist, ORD_BY_USER[u], idx, CF, PSTATS, P_DOW, P_HOUR, True)
        s = BOOSTER.predict(f[COLS])
        out = f.assign(score=s).sort_values(["score", "product_id"], ascending=[False, True]).head(10)["product_id"].tolist()
        n_cand = int(len(f))
    return {"user": u, "items": out, "candidates": n_cand, "compute_ms": round((time.perf_counter() - t) * 1000, 2), **env()}

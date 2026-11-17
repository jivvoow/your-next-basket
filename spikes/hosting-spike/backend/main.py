"""Hosting spike: minimal FastAPI app with DUMMY responses only.

Purpose: measure cost, cold start, warm latency, memory and limits on free hosts
(Vercel Hobby, Render Free, local). No Instacart data, no ML dependencies.

Every recommendation-like response carries source="dummy" so it can never be
mistaken for a real model result.
"""

from __future__ import annotations

import os
import platform
import sys
import time
import uuid
from pathlib import Path

_MODULE_START = time.perf_counter()

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

SPIKE_VERSION = "spike-0"
INSTANCE_ID = uuid.uuid4().hex[:8]  # new value = new process/instance (cold start)
BOOT_WALL = time.time()
_request_count = 0

app = FastAPI(title="Your Next Basket — hosting spike", version=SPIKE_VERSION)

# Spike only: dummy data, no secrets, so any origin may call it.
# The real project will restrict origins to the deployed frontend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    expose_headers=["X-Process-Time-Ms", "X-Instance-Id"],
)


@app.middleware("http")
async def timing_header(request: Request, call_next):
    global _request_count
    _request_count += 1
    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time-Ms"] = f"{(time.perf_counter() - start) * 1000:.2f}"
    response.headers["X-Instance-Id"] = INSTANCE_ID
    return response


# ---------------------------------------------------------------- environment


def detect_platform() -> str:
    if os.environ.get("VERCEL"):
        return "vercel"
    if os.environ.get("RENDER"):
        return "render"
    return "local"


def _read_proc_status_kb(field: str) -> int | None:
    """Linux only: VmRSS (current) / VmHWM (peak) from /proc/self/status, in kB."""
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith(field + ":"):
                return int(line.split()[1])
    except OSError:
        return None
    return None


def _read_cgroup_limit_bytes() -> int | None:
    """Container memory limit as seen by the process (cgroup v2, then v1)."""
    for path in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = Path(path).read_text().strip()
        except OSError:
            continue
        if raw.isdigit():
            value = int(raw)
            # v1 reports a huge number when unlimited
            return value if value < 1 << 60 else None
        return None  # "max" = unlimited
    return None


def memory_info() -> dict:
    rss = _read_proc_status_kb("VmRSS")
    peak = _read_proc_status_kb("VmHWM")
    limit = _read_cgroup_limit_bytes()
    return {
        "rss_mb": round(rss / 1024, 1) if rss else None,
        "peak_rss_mb": round(peak / 1024, 1) if peak else None,
        "cgroup_limit_mb": round(limit / 1024 / 1024) if limit else None,
        "note": None if rss else "unavailable on this OS (measure externally)",
    }


def cpu_info() -> dict:
    try:
        affinity = len(os.sched_getaffinity(0))  # type: ignore[attr-defined]
    except AttributeError:
        affinity = None
    return {"os_cpu_count": os.cpu_count(), "usable_cpus": affinity}


IMPORT_MS = round((time.perf_counter() - _MODULE_START) * 1000, 2)

# ---------------------------------------------------------------- endpoints


@app.get("/")
def root():
    return {"service": "ynb-hosting-spike", "version": SPIKE_VERSION, "docs": "/docs"}


@app.get("/health")
def health():
    uptime = time.time() - BOOT_WALL
    return {
        "status": "ok",
        "version": SPIKE_VERSION,
        "platform": detect_platform(),
        "region": os.environ.get("VERCEL_REGION") or os.environ.get("RENDER_REGION"),
        "python": sys.version.split()[0],
        "os": platform.platform(),
        "instance_id": INSTANCE_ID,
        "request_index": _request_count,  # 1 => first request served by this instance
        "instance_uptime_s": round(uptime, 2),
        "module_import_ms": IMPORT_MS,
        "memory": memory_info(),
        "cpu": cpu_info(),
    }


def _dummy_items(seed: str, k: int) -> list[dict]:
    """Deterministic fake items. Names say 'Dummy' on purpose."""
    base = sum(map(ord, seed)) % 97
    items = []
    for rank in range(1, k + 1):
        pid = (base * 31 + rank * 7) % 1000
        items.append(
            {
                "rank": rank,
                "product_id": f"dummy-{pid:03d}",
                "name": f"Dummy product {pid:03d}",
                "score": round(1.0 / rank, 4),
            }
        )
    return items


def _envelope(input_key: str, items: list[dict]) -> dict:
    return {
        "source": "dummy",  # never "live"/"precomputed": nothing here is a model output
        "model_version": SPIKE_VERSION,
        "input_key": input_key,
        "instance_id": INSTANCE_ID,
        "items": items,
    }


@app.get("/api/recs")
def customer_recs(customer: str = "demo-1", k: int = 10):
    k = max(1, min(k, 50))
    return _envelope(f"customer={customer}&k={k}", _dummy_items(customer, k))


class BasketRequest(BaseModel):
    items: list[str] = Field(default_factory=list, max_length=100)
    k: int = Field(default=10, ge=1, le=50)


@app.post("/api/basket/recs")
def basket_recs(req: BasketRequest):
    key = ",".join(sorted(req.items))
    return _envelope(f"basket={key}&k={req.k}", _dummy_items(key or "empty", req.k))


@app.get("/api/cpu-bench")
def cpu_bench(n: int = 2_000_000):
    """Fixed pure-Python workload to compare CPU share between hosts (0.1 vs 1 vCPU)."""
    n = max(1, min(n, 5_000_000))
    start = time.perf_counter()
    acc = 0
    for i in range(n):
        acc = (acc + i * i) % 1_000_003
    return {"n": n, "checksum": acc, "elapsed_ms": round((time.perf_counter() - start) * 1000, 2)}

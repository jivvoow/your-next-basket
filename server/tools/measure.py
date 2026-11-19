"""Phase 5 local measurement of server/app.py (synthetic bundle): cold start, first response, warm latency, memory.

    .venv/Scripts/python server/tools/measure.py [--runs 5] [--warm 240] [--out server/results/local.json]

* cold start  = process spawn -> first successful /api/recommendations/D01 (import + bundle load + uvicorn + 1st call)
* import cost = fresh interpreter, M1-only dependency set vs the real server (adds scipy + cosine matrix = M2)
* warm        = sequential requests over the 24 demo customers; server-side per-model time from Server-Timing
* memory      = RSS of the server process after start and after the warm run (psutil)
Local numbers are NOT Vercel numbers (no network, no function sandbox); see server/README.md for how they relate.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import statistics as st
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}


def q(xs: list[float]) -> dict:
    xs = sorted(xs)
    pick = lambda p: xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]  # noqa: E731
    return {"n": len(xs), "p50": round(pick(0.5), 2), "p95": round(pick(0.95), 2), "max": round(xs[-1], 2)}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url: str, timeout: float = 10) -> tuple[int, bytes, dict]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def import_cost(runs: int) -> dict:
    sets = {
        "m1_only_deps (numpy, pandas, fastapi, ynb M1)": "import numpy, pandas, fastapi; import ynb.models.m1_personal",
        "server (adds scipy.sparse + M2 code)": "import numpy, pandas, fastapi, scipy.sparse; import ynb.serving.live",
        "server + bundle load (import server.app)": "import server.app",
    }
    out = {}
    for name, code in sets.items():
        ts = []
        for _ in range(runs):
            t = time.perf_counter()
            subprocess.run([PY, "-c", code], cwd=ROOT, env=ENV, check=True, capture_output=True)
            ts.append((time.perf_counter() - t) * 1000)
        out[name] = q(ts)
    return out


def tree_rss_mb(pid: int) -> float:
    """RSS of the server process tree (on Windows the venv python.exe is a launcher with the real interpreter as child)."""
    p = psutil.Process(pid)
    return round(sum(x.memory_info().rss for x in [p, *p.children(recursive=True)]) / 1024**2, 1)


def spawn(port: int) -> subprocess.Popen:
    return subprocess.Popen([PY, "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                            cwd=ROOT, env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cold_start(runs: int) -> dict:
    rows = []
    for _ in range(runs):
        port = free_port()
        t0 = time.perf_counter()
        p = spawn(port)
        try:
            base = f"http://127.0.0.1:{port}"
            while True:
                try:
                    code, _, _ = get(f"{base}/api/health", 1)
                    if code == 200:
                        break
                except OSError:
                    pass
                if p.poll() is not None:
                    raise SystemExit("server exited during start")
                time.sleep(0.01)
            ready = (time.perf_counter() - t0) * 1000
            t1 = time.perf_counter()
            code, body, hdr = get(f"{base}/api/recommendations/D01")
            first = (time.perf_counter() - t1) * 1000
            assert code == 200, code
            t2 = time.perf_counter()
            get(f"{base}/api/recommendations/D01")
            second = (time.perf_counter() - t2) * 1000
            h = json.loads(get(f"{base}/api/health")[1])
            rows.append({"spawn_to_ready_ms": round(ready, 1), "first_request_ms": round(first, 1), "second_request_ms": round(second, 1),
                         "spawn_to_first_response_ms": round(ready + first, 1), "first_server_timing": hdr.get("server-timing") or hdr.get("Server-Timing"),
                         "import_ms": h["startup_ms"]["import"], "bundle_load_ms": h["startup_ms"]["load"],
                         "rss_after_start_mb": h["memory_mb"], "process_tree_rss_mb": tree_rss_mb(p.pid)})
        finally:
            p.terminate()
            p.wait(10)
    keys = ["spawn_to_ready_ms", "first_request_ms", "second_request_ms", "spawn_to_first_response_ms", "import_ms", "bundle_load_ms", "rss_after_start_mb", "process_tree_rss_mb"]
    return {"runs": rows, "summary": {k: q([r[k] for r in rows]) for k in keys}}


def warm(n: int, conc: list[int]) -> dict:
    port = free_port()
    p = spawn(port)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(500):
            try:
                if get(f"{base}/api/health", 1)[0] == 200:
                    break
            except OSError:
                time.sleep(0.02)
        ids = [f"D{i:02d}" for i in range(1, 25)]
        get(f"{base}/api/recommendations/D01")  # first call excluded (see cold_start)
        rss0 = json.loads(get(f"{base}/api/health")[1])["memory_mb"]

        def one(i: int):
            t = time.perf_counter()
            code, body, hdr = get(f"{base}/api/recommendations/{ids[i % len(ids)]}")
            ms = (time.perf_counter() - t) * 1000
            assert code == 200
            stt = dict(x.split(";dur=") for x in (hdr.get("server-timing") or hdr.get("Server-Timing")).split(", "))
            return ms, {k: float(v) for k, v in stt.items()}, len(body)

        res = [one(i) for i in range(n)]
        seq = {"requests": n, "client_ms": q([r[0] for r in res]), **{f"server_{k}_ms": q([r[1][k] for r in res]) for k in ("m1", "m0", "m2")},
               "response_kb": round(st.median(r[2] for r in res) / 1024, 1)}
        cc = []
        for w in conc:
            t = time.perf_counter()
            with ThreadPoolExecutor(w) as ex:
                rr = list(ex.map(one, range(n)))
            wall = time.perf_counter() - t
            cc.append({"workers": w, "requests": n, "throughput_rps": round(n / wall, 1), "client_ms": q([r[0] for r in rr])})
        rss1 = json.loads(get(f"{base}/api/health")[1])["memory_mb"]
        return {"sequential": seq, "concurrency": cc, "rss_mb": {"after_first_request": rss0, "after_warm_runs": rss1, "process_tree": tree_rss_mb(p.pid)}}
    finally:
        p.terminate()
        p.wait(10)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--warm", type=int, default=240)
    ap.add_argument("--out", default=str(ROOT / "server" / "results" / "local.json"))
    a = ap.parse_args()
    man = json.loads((ROOT / "artifacts/serving/synthetic_server/server_manifest.json").read_text())
    out = {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "where": "local (Windows dev machine, loopback) — not Vercel",
        "python": platform.python_version(), "machine": platform.machine(), "cpu_count": os.cpu_count(),
        "dataset": man["dataset"], "dataset_version": man["dataset_version"], "model_versions": man["model_versions"],
        "bundle_kb": {f: round(e["bytes"] / 1024, 1) for f, e in man["files"].items()},
        "import_cost_ms": import_cost(a.runs),
        "cold_start": cold_start(a.runs),
        "warm": warm(a.warm, [1, 5, 10]),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

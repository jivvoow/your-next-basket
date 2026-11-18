"""Measure a spike-2 app (local or deployed). Standard library only.

  python tools/measure.py --url http://127.0.0.1:8001 --label local-m3 --warm 100 --conc 1,5,10,20
  python tools/measure.py --url https://<project>.vercel.app --label vercel-m3-cold --warm 30 --conc ""

The first request tells whether it hit a fresh instance (request_index == 1, small uptime).
Client times include connection setup (new HTTPS connection per request, like spike 1).
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def call(url: str, timeout: float = 120.0) -> tuple[float, dict]:
    t = time.perf_counter()
    with urllib.request.urlopen(url, timeout=timeout) as r:
        body = json.loads(r.read())
    return (time.perf_counter() - t) * 1000, body


def q(values: list[float]) -> dict:
    v = sorted(values)
    if not v:
        return {}
    pick = lambda p: round(v[min(len(v) - 1, max(0, round(p / 100 * (len(v) - 1))))], 1)  # noqa: E731
    return {"n": len(v), "p50": pick(50), "p95": pick(95), "max": round(v[-1], 1)}


def batch(url: str, n: int, workers: int, start_user: int) -> dict:
    urls = [f"{url}/api/recs?u={start_user + i}" for i in range(n)]
    t = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(lambda u: call(u), urls))
    wall = time.perf_counter() - t
    return {"workers": workers, "requests": n, "wall_s": round(wall, 2), "throughput_rps": round(n / wall, 2),
            "client_ms": q([r[0] for r in res]), "server_compute_ms": q([r[1]["compute_ms"] for r in res]),
            "instances": sorted({r[1]["instance_id"] for r in res}), "max_rss_mb": max((r[1]["rss_mb"] or 0) for r in res),
            "max_peak_rss_mb": max((r[1]["peak_rss_mb"] or 0) for r in res), "candidates_median": sorted(r[1]["candidates"] for r in res)[n // 2]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--warm", type=int, default=50)
    ap.add_argument("--conc", default="1,5,10,20")
    ap.add_argument("--conc-n", type=int, default=100)
    a = ap.parse_args()
    url = a.url.rstrip("/")
    R: dict = {"label": a.label, "url_kind": "local" if "127.0.0.1" in url else "remote", "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    ms, body = call(f"{url}/api/recs?u=1")
    R["first_request"] = {"client_ms": round(ms, 1), "server_compute_ms": body["compute_ms"], "request_index": body["request_index"], "uptime_s": body["uptime_s"],
                          "fresh_instance": body["request_index"] == 1, "import_ms": body["import_ms"], "artifact_load_ms": body["artifact_load_ms"],
                          "rss_mb": body["rss_mb"], "peak_rss_mb": body["peak_rss_mb"], "mode": body["mode"], "platform": body["platform"],
                          "region": body["region"], "python": body["python"], "source": body["source"]}
    print("first", R["first_request"], flush=True)
    if a.warm:
        R["warm_sequential"] = batch(url, a.warm, 1, 2)
        print("warm", {k: R["warm_sequential"][k] for k in ("client_ms", "server_compute_ms", "max_rss_mb", "instances")}, flush=True)
    R["concurrency"] = []
    for c in [int(x) for x in a.conc.split(",") if x]:
        r = batch(url, a.conc_n, c, 1000 * c)
        R["concurrency"].append(r)
        print("conc", c, {k: r[k] for k in ("client_ms", "server_compute_ms", "throughput_rps", "instances", "max_rss_mb")}, flush=True)
    out = Path(__file__).resolve().parents[1] / "results" / f"{a.label}.json"
    out.write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding="utf-8")
    print("saved", out.name)


if __name__ == "__main__":
    main()

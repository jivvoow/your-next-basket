"""Measure a deployed (or local) spike backend. Standard library only.

Usage:
  python tools/measure.py --url https://xxx.vercel.app --label vercel-cold-1
  python tools/measure.py --url http://127.0.0.1:8000 --label local --warm 50

Run "cold" measurements only after the service has been idle long enough
(Render: >15 min). The first request's server fields (request_index, uptime)
tell whether it actually hit a fresh instance.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def call(url: str, data: dict | None = None, timeout: float = 180.0) -> tuple[float, dict, dict]:
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method="POST" if body else "GET")
    if body:
        req.add_header("Content-Type", "application/json")
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read())
        headers = {k.lower(): v for k, v in resp.headers.items()}
    return (time.perf_counter() - start) * 1000, payload, headers


def pct(values: list[float], p: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(p / 100 * (len(ordered) - 1))))
    return round(ordered[idx], 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--warm", type=int, default=30)
    args = ap.parse_args()
    base = args.url.rstrip("/")

    first_ms, first, _ = call(f"{base}/health")
    print(f"first /health: {first_ms:.0f} ms  instance={first['instance_id']} "
          f"request_index={first['request_index']} uptime={first['instance_uptime_s']}s")

    totals, server = [], []
    instances = set()
    for i in range(args.warm):
        if i % 2:
            ms, body, h = call(f"{base}/api/recs?customer=demo-{i}&k=10")
        else:
            ms, body, h = call(f"{base}/api/basket/recs", {"items": [f"p{i}", "p1"], "k": 10})
        assert body["source"] == "dummy"
        totals.append(ms)
        server.append(float(h.get("x-process-time-ms", "nan")))
        instances.add(h.get("x-instance-id"))

    _, bench, _ = call(f"{base}/api/cpu-bench")
    _, after, _ = call(f"{base}/health")

    result = {
        "label": args.label,
        "url": base,
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "first_request": {
            "total_ms": round(first_ms, 1),
            "hit_fresh_instance": first["request_index"] == 1,
            "instance_uptime_s": first["instance_uptime_s"],
            "module_import_ms": first["module_import_ms"],
        },
        "warm": {
            "n": args.warm,
            "total_ms_p50": pct(totals, 50),
            "total_ms_p95": pct(totals, 95),
            "total_ms_max": round(max(totals), 1),
            "server_ms_p50": round(statistics.median(server), 2),
            "distinct_instances": len(instances),
        },
        "cpu_bench_ms": bench["elapsed_ms"],
        "health_after": after,
    }
    out = Path(__file__).resolve().parent.parent / "results" / f"{args.label}.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("first_request", "warm", "cpu_bench_ms")}, indent=2))
    print(f"memory: {after['memory']}  cpu: {after['cpu']}  python: {after['python']}")
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()

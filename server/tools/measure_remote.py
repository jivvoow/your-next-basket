"""Phase 6 measurement of the deployed demo API (D-030 A ①). Synthetic data only; read-only GET requests.

    .venv/Scripts/python server/tools/measure_remote.py --url https://<host> --label <name> [--warm 120] [--parallel 0]

* first   = the very first request of this run (/api/recommendations/D01), client total time. It is a cold start
            when the instance id it reports was not seen in any earlier result file (`--known` results) and the
            server-side import/load timings are reported for that instance via /api/health.
* warm    = sequential requests over the 24 demo customers; client total, time to first byte and the server's own
            per-model compute time (Server-Timing).
* parallel= optional burst of N concurrent requests (stability: status codes, instances used).
* memory  = RSS reported by /api/health after the warm run.
"""

from __future__ import annotations

import argparse
import http.client
import json
import ssl
import statistics as st
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
IDS = [f"D{i:02d}" for i in range(1, 25)]
CTX = ssl.create_default_context()


def q(xs: list[float]) -> dict:
    xs = sorted(xs)
    if not xs:
        return {"n": 0}
    pick = lambda p: xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))]  # noqa: E731
    return {"n": len(xs), "p50": round(pick(0.5), 1), "p95": round(pick(0.95), 1), "max": round(xs[-1], 1), "mean": round(st.mean(xs), 1)}


def get(host: str, path: str) -> dict:
    """One GET on a fresh TLS connection (like a browser's first request): total, ttfb, status, headers, body."""
    t0 = time.perf_counter()
    c = http.client.HTTPSConnection(host, timeout=30, context=CTX)
    try:
        c.request("GET", path, headers={"User-Agent": "ynb-measure/1"})
        r = c.getresponse()
        ttfb = time.perf_counter() - t0
        body = r.read()
        total = time.perf_counter() - t0
        hdr = {k.lower(): v for k, v in r.getheaders()}
        return {"status": r.status, "total_ms": total * 1000, "ttfb_ms": ttfb * 1000, "headers": hdr, "body": body}
    finally:
        c.close()


def server_ms(h: dict) -> float | None:
    s = h.get("server-timing")
    if not s:
        return None
    return sum(float(p.split("dur=")[1]) for p in s.split(",") if "dur=" in p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--warm", type=int, default=120)
    ap.add_argument("--parallel", type=int, default=0)
    ap.add_argument("--idle", default="", help="idle time before this run, as observed (free text, recorded)")
    ap.add_argument("--outdir", default=str(ROOT / "server" / "results"))
    a = ap.parse_args()
    host = urlparse(a.url).netloc
    outdir = Path(a.outdir)
    known = set()
    for f in outdir.glob("vercel-*.json"):
        try:
            known |= set(json.loads(f.read_text(encoding="utf-8")).get("instances_seen", []))
        except (OSError, ValueError):
            pass

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    first = get(host, "/api/recommendations/D01")
    fb = json.loads(first["body"]) if first["status"] == 200 else {}
    health0 = get(host, "/api/health")
    h0 = json.loads(health0["body"]) if health0["status"] == 200 else {}
    first_instance = fb.get("instance")
    new_instance = first_instance is not None and first_instance not in known

    warm, errors, instances = [], {}, {first_instance} if first_instance else set()
    for i in range(a.warm):
        r = get(host, f"/api/recommendations/{IDS[i % len(IDS)]}")
        if r["status"] != 200:
            errors[r["status"]] = errors.get(r["status"], 0) + 1
            continue
        b = json.loads(r["body"])
        instances.add(b["instance"])
        ok = b["dataset"] == "synthetic" and len(b["repeat"]["M1"]) == 10 and all(x["provenance"] == "LIVE" for x in b["repeat"]["M1"])
        if not ok:
            errors["bad_body"] = errors.get("bad_body", 0) + 1
        warm.append({"total": r["total_ms"], "ttfb": r["ttfb_ms"], "server": server_ms(r["headers"]),
                     "m2": float(r["headers"]["server-timing"].split("m2;dur=")[1].split(",")[0])})

    burst = None
    if a.parallel:
        with ThreadPoolExecutor(a.parallel) as ex:
            rs = list(ex.map(lambda i: get(host, f"/api/recommendations/{IDS[i % len(IDS)]}"), range(a.parallel * 4)))
        codes: dict = {}
        for r in rs:
            codes[r["status"]] = codes.get(r["status"], 0) + 1
            if r["status"] == 200:
                instances.add(json.loads(r["body"])["instance"])
        burst = {"concurrency": a.parallel, "requests": len(rs), "status": codes, "total_ms": q([r["total_ms"] for r in rs])}

    health1 = get(host, "/api/health")
    h1 = json.loads(health1["body"]) if health1["status"] == 200 else {}
    res = {
        "label": a.label, "url": a.url, "started_utc": started, "idle_before": a.idle,
        "region": h0.get("region"), "edge": first["headers"].get("x-vercel-id", "").split("::")[0],
        "dataset": h0.get("dataset"), "model_versions": h0.get("model_versions"),
        "first_request": {"status": first["status"], "total_ms": round(first["total_ms"], 1), "ttfb_ms": round(first["ttfb_ms"], 1),
                          "server_ms": server_ms(first["headers"]), "instance": first_instance, "new_instance": new_instance,
                          "instance_startup_ms": h0.get("startup_ms") if h0.get("instance") == first_instance else None},
        "warm": {"requests": a.warm, "errors": errors, "total_ms": q([w["total"] for w in warm]), "ttfb_ms": q([w["ttfb"] for w in warm]),
                 "server_compute_ms": q([w["server"] for w in warm if w["server"] is not None]), "m2_ms": q([w["m2"] for w in warm])},
        "burst": burst,
        "memory_mb_after": h1.get("memory_mb"), "memory_instance": h1.get("instance"),
        "instances_seen": sorted(i for i in instances if i),
        "note": "client = this PC in Korea; every request opens a new TLS connection (worst case, like a first visit)",
    }
    out = outdir / f"vercel-icn1-{a.label}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("region", "edge", "first_request", "memory_mb_after")}, ensure_ascii=False))
    print("warm total", res["warm"]["total_ms"], "server", res["warm"]["server_compute_ms"], "errors", errors)
    if burst:
        print("burst", burst)
    print("->", out.relative_to(ROOT))


if __name__ == "__main__":
    main()

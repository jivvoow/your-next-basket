"""Phase 3-1: run the harness end-to-end on the real validation split with
DIAGNOSTIC recommenders only (oracle, random). No model is trained.

Usage: .venv/Scripts/python scripts/eval_sanity.py
Outputs (local, D-004): reports/phase3/runs/<run_id>/, reports/phase3/01_harness_sanity.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from ynb.evaluation.data import load_eval_data
from ynb.evaluation.diagnostics import oracle_recommender, random_recommender
from ynb.evaluation.runner import ProtectedSplitError, evaluate, save_run

OUT = Path(__file__).resolve().parents[1] / "reports" / "phase3"


def main() -> None:
    t0 = time.perf_counter()
    d = load_eval_data("val", fit_pct=20)
    print(f"val users {len(d.user_index)} | targets {len(d.targets)} | fallback ranking {len(d.popularity_ranking)}", flush=True)
    results = {}
    for name, make in (
        ("diag_oracle", lambda: oracle_recommender(d.targets, d.user_index, d.popularity_ranking, 10)),
        ("diag_random", lambda: random_recommender(d.user_index, d.popularity_ranking, 10, seed=0)),
    ):
        t = time.perf_counter()
        recs = make()
        s1, p1 = evaluate(recs, d, allow_diagnostic_sources=True)
        s2, _ = evaluate(recs, d, allow_diagnostic_sources=True)
        same = json.dumps(s1, sort_keys=True, default=str) == json.dumps(s2, sort_keys=True, default=str)
        cfg = {"name": name, "split": "val", "k": 10, "fallback_fit_pct": 20, "n_boot": 1000, "seed": 0, "diagnostic": True}
        path = save_run(s1, p1, cfg)
        results[name] = {"run_dir": str(path.relative_to(OUT.parents[1])), "reproducible": same,
                         "seconds": round(time.perf_counter() - t, 1),
                         "overall": {k: v for k, v in s1["overall"].items()},
                         "sources": s1["sources"], "beyond_accuracy": s1["beyond_accuracy"],
                         "basket_bin": {b: {"users": v["users"], "recall@10": v["recall@10"]["mean"], "ndcg@10": v["ndcg@10"]["mean"]} for b, v in s1["segments"]["basket_bin"].items()}}
        print(name, "ndcg@10", round(s1["overall"]["ndcg@10"]["mean"], 4), "recall@10", round(s1["overall"]["recall@10"]["mean"], 4), "reproducible", same, flush=True)

    try:
        dt = load_eval_data("test", fit_pct=20)
        evaluate(random_recommender(dt.user_index, dt.popularity_ranking, 10), dt, allow_diagnostic_sources=True, n_boot=10)
        results["test_guard"] = "FAILED: test split was evaluated"
    except ProtectedSplitError as e:
        results["test_guard"] = f"refused as expected: {e}"
    results["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "01_harness_sanity.json").write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("test guard:", results["test_guard"])
    print("done", results["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

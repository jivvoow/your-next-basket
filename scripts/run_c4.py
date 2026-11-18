"""Phase 3-7: C4 training-scale comparison (D-005a, pre-registered in configs/experiments/c4_scale_v1.json).

Retrain the fitted parts (popularity, item-CF, LightGBM) on 20/40/60/100% of Train and evaluate
on the SAME validation users. The C4 judgement (a/b/c) is computed by the rules in the config.
Test is never touched.

Usage: .venv/Scripts/python -u scripts/run_c4.py
Outputs (local only, D-004): reports/phase3/09_c4_scale.json
"""

from __future__ import annotations

import gc
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import dev_train_users, history_before_target, stable_bucket
from ynb.evaluation.bootstrap import paired_difference
from ynb.evaluation.data import load_tables
from ynb.evaluation.runner import EvalData, evaluate
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/c4_scale_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3" / "09_c4_scale.json"
REPEAT_MODELS = ["M0", "M1", "M3_B"]
METRICS = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]


def rss_mb() -> float | None:
    try:
        import psutil

        return round(psutil.Process(os.getpid()).memory_info().rss / 1024**2, 1)
    except ImportError:  # optional
        return None


def run_level(pct: int, tables, users, targets, products, unknown) -> dict:
    ev_cfg, mc = CFG["evaluation"], CFG["models"]
    k, nb, seed = ev_cfg["k"], ev_cfg["n_boot"], ev_cfg["seed"]
    t0 = time.perf_counter()
    fit_ids = dev_train_users(users, pct)
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    assert set(fit_ids).isdisjoint(val_ids) and users.set_index("user_id").loc[fit_ids, "group"].eq("train").all()

    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    vu = users[users["user_id"].isin(val_ids)]
    ev = EvalData(vu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True), targets[targets["user_id"].isin(val_ids)],
                  frozenset(unknown), m0.ranking, len(products), "val")
    h_val = history_before_target(tables, users, groups=("val",))
    timings: dict = {}
    recs: dict = {}

    t = time.perf_counter()
    recs["M0"] = m0.recommend(val_ids, k)
    recs["M1"] = PersonalModel(mc["M1"]["lambda"]).recommend(h_val, val_ids, m0.ranking, k)
    timings["m0_m1"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    d = mc["M2_discovery"]
    cos = ItemCF(d["similarity"], d["min_support"], d["n_neighbors"]).fit(h_fit)
    recs["M2_discovery"] = cos.recommend(h_val, val_ids, m0.ranking, k, weighting=d["weighting"], exclude_history=True, lam=d["lambda"])
    del cos
    timings["m2"] = round(time.perf_counter() - t, 1)

    t = time.perf_counter()
    m3 = mc["M3_B"]
    b = stable_bucket(fit_ids, m3["inner_split"]["salt"], 100)
    in_tr = pd.Index(fit_ids[b < m3["inner_split"]["train_pct"]]).sort_values()
    in_va = pd.Index(fit_ids[b >= m3["inner_split"]["train_pct"]]).sort_values()
    cf = ItemCF("conditional", 30, 100).fit(h_fit)
    cols = BASE_FEATURES + CONTEXT_FEATURES
    F = {name: build_features(tables, users, ids, fit_ids, cf, products, unknown, with_context=True) for name, ids in (("inner_train", in_tr), ("inner_val", in_va), ("val", val_ids))}
    rows = {n: int(len(f)) for n, f in F.items()}
    timings["m3_features"] = round(time.perf_counter() - t, 1)
    mem_features = rss_mb()
    t = time.perf_counter()
    ranker = LambdaRanker(cols, m3["params"], m3["num_boost_round"], m3["early_stopping_rounds"]).fit(F["inner_train"], targets, F["inner_val"], targets)
    timings["m3_train"] = round(time.perf_counter() - t, 1)
    del F["inner_train"], F["inner_val"]
    gc.collect()
    recs["M3_B"] = ranker.recommend(F["val"], val_ids, m0.ranking, k)
    m3_info = {"best_iteration": ranker.info["best_iteration"], "feature_rows": rows}
    del F, cf, ranker
    gc.collect()

    t = time.perf_counter()
    summ, per_user = {}, {}
    for name, r in recs.items():
        s, p = evaluate(r, ev, n_boot=nb, seed=seed)
        summ[name] = {"overall": {m: s["overall"][m] for m in METRICS}, "segments": {lab: {"users": v["users"], "ndcg@10": v["ndcg@10"]} for lab, v in s["segments"]["history_bin"].items()},
                      "catalog_coverage": s["beyond_accuracy"]["catalog_coverage"], "share_top1pct_popular": s["beyond_accuracy"]["share_of_recs_in_top1pct_popular"]}
        per_user[name] = p
    pairs = {}
    for pair in CFG["c4_criteria"]["b_paired_signs"]["pairs"]:
        a, bb = [x.strip() for x in pair.split(" - ")]
        pairs[pair] = paired_difference(per_user[a], per_user[bb], CFG["c4_criteria"]["b_paired_signs"]["metrics"], n_boot=nb, seed=seed)
    seg = {lab: paired_difference(per_user["M3_B"].loc[ids], per_user["M1"].loc[ids], ["ndcg@10"], n_boot=nb, seed=seed)["ndcg@10"]
           for lab, ids in per_user["M1"].groupby("history_bin", observed=True).groups.items()}
    timings["evaluate"] = round(time.perf_counter() - t, 1)
    return {
        "fit_pct": pct, "train_users": int(len(fit_ids)), "inner_train_users": int(len(in_tr)), "inner_val_users": int(len(in_va)),
        "validation_users": int(len(val_ids)), "summary": summ, "paired": pairs, "m3_minus_m1_by_history_bin": seg, "m3": m3_info,
        "timings_seconds": timings, "runtime_seconds": round(time.perf_counter() - t0, 1), "rss_mb_after_features": mem_features,
    }


def sign(x: float) -> int:
    return int(np.sign(round(x, 12)))


def conclusions(lv: dict) -> dict:
    s = lv["summary"]
    ranking = sorted(REPEAT_MODELS, key=lambda m: -s[m]["overall"]["ndcg@10"]["mean"])
    signs = {f"{p}|{m}": sign(v[m]["mean"]) for p, v in lv["paired"].items() for m in CFG["c4_criteria"]["b_paired_signs"]["metrics"]}
    seg = {lab: sign(v["mean"]) for lab, v in lv["m3_minus_m1_by_history_bin"].items()}
    best_repeat = max(REPEAT_MODELS, key=lambda m: s[m]["overall"]["recall_repeat@10"]["mean"])
    best_new = max(REPEAT_MODELS + ["M2_discovery"], key=lambda m: s[m]["overall"]["recall_new@10"]["mean"])

    def verdict(ci: dict) -> str:
        return "higher" if ci["lo"] > 0 else "lower" if ci["hi"] < 0 else "inconclusive"

    return {"a_ranking": ranking, "b_signs": signs, "c_segment_signs": seg, "c_best_repeat": best_repeat, "c_best_new": best_new,
            "info_ci_verdicts": {p: {m: verdict(v[m]) for m in v} for p, v in lv["paired"].items()}}


def compare(c1: dict, c2: dict) -> dict:
    a = c1["a_ranking"] == c2["a_ranking"]
    b = c1["b_signs"] == c2["b_signs"]
    c = c1["c_segment_signs"] == c2["c_segment_signs"] and c1["c_best_repeat"] == c2["c_best_repeat"] and c1["c_best_new"] == c2["c_best_new"]
    diffs = {k: (c1["b_signs"][k], c2["b_signs"].get(k)) for k in c1["b_signs"] if c1["b_signs"][k] != c2["b_signs"].get(k)}
    segd = {k: (c1["c_segment_signs"][k], c2["c_segment_signs"].get(k)) for k in c1["c_segment_signs"] if c1["c_segment_signs"][k] != c2["c_segment_signs"].get(k)}
    return {"a": a, "b": b, "c": c, "all": a and b and c, "b_differences": diffs, "c_segment_differences": segd}


def main() -> None:
    t0 = time.perf_counter()
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    R: dict = {"config": CFG, "levels": {}, "failures": {}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for pct in CFG["fit_pcts"]:
        print(f"== level {pct}%", flush=True)
        try:
            lv = run_level(pct, tables, users, targets, products, unknown)
            R["levels"][str(pct)] = lv
            print(f"   {pct}% done in {lv['runtime_seconds']}s {lv['timings_seconds']} rss {lv['rss_mb_after_features']}MB",
                  {m: round(lv['summary'][m]['overall']['ndcg@10']['mean'], 4) for m in lv['summary']}, flush=True)
        except MemoryError as e:  # recorded, not retried with other settings (pre-registered)
            R["failures"][str(pct)] = f"MemoryError: {e}"
            print(f"   {pct}% FAILED: MemoryError", flush=True)
        gc.collect()
        OUT.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")  # partial results survive a crash

    done = [p for p in CFG["fit_pcts"] if str(p) in R["levels"]]
    C = {p: conclusions(R["levels"][str(p)]) for p in done}
    R["conclusions"] = C
    R["comparisons"] = {f"{a} vs {b}": compare(C[a], C[b]) for a, b in zip(done, done[1:])}
    adequate = next((a for a, b in zip(done, done[1:]) if R["comparisons"][f"{a} vs {b}"]["all"]), None)
    R["decision"] = {"adequate_level": adequate if adequate is not None else (100 if 100 in done else None), "levels_completed": done,
                     "rule": CFG["c4_criteria"]["decision_rule"]}
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    OUT.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    for k, v in R["comparisons"].items():
        print(k, {x: v[x] for x in ("a", "b", "c", "all")}, v["b_differences"] or "", v["c_segment_differences"] or "")
    print("decision", R["decision"], "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

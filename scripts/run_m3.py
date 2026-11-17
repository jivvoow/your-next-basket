"""Phase 3-6: M3 LightGBM LambdaRank (D-016).

Train on inner-train (80% of train 20% sample), early stopping + 8-config
selection on inner-validation (20%), per context version A/B. External
validation evaluated once per selected version. Test untouched.

Usage: .venv/Scripts/python -u scripts/run_m3.py
Outputs (local, D-004): reports/phase3/05_m3.json, runs/, artifacts/m3/*.txt
"""

from __future__ import annotations

import itertools
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.leakage import check_invariant_to_target_context, check_invariant_to_targets, check_split_independence
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import dev_train_users, history_before_target, stable_bucket
from ynb.evaluation.bootstrap import paired_difference
from ynb.evaluation.data import load_eval_data, load_tables
from ynb.evaluation.runner import EvalData, evaluate, save_run
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/m3_lgbm_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"
ART = ROOT / "artifacts" / "m3"
COLS = {"A": BASE_FEATURES, "B": BASE_FEATURES + CONTEXT_FEATURES}
CMP = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]


def mb(df: pd.DataFrame) -> float:
    return round(df.memory_usage(deep=True).sum() / 1024**2, 1)


def main() -> None:
    t0 = time.perf_counter()
    k, nb, seed = CFG["k"], CFG["n_boot"], CFG["seed"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    R: dict = {"config": CFG}

    fit_ids = dev_train_users(users, CFG["fit_pct"])
    b = stable_bucket(fit_ids, CFG["inner_split"]["salt"], 100)
    in_tr = pd.Index(fit_ids[b < CFG["inner_split"]["train_pct"]]).sort_values()
    in_va = pd.Index(fit_ids[b >= CFG["inner_split"]["train_pct"]]).sort_values()
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    R["populations"] = {"train_sample": int(len(fit_ids)), "inner_train": int(len(in_tr)), "inner_val": int(len(in_va)), "validation": int(len(val_ids))}

    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    cf = ItemCF("conditional", 30, 100).fit(h_fit)

    # ---- features (built once with context; version A uses the base columns)
    tf = time.perf_counter()
    F = {name: build_features(tables, users, ids, fit_ids, cf, products, unknown, with_context=True)
         for name, ids in (("inner_train", in_tr), ("inner_val", in_va), ("val", val_ids))}
    R["features"] = {
        "seconds": round(time.perf_counter() - tf, 1),
        "rows": {n: int(len(f)) for n, f in F.items()},
        "memory_mb_with_context": {n: mb(f) for n, f in F.items()},
        "memory_mb_without_context": {n: mb(f[["user_id", "product_id"] + BASE_FEATURES]) for n, f in F.items()},
        "candidates_per_user_val": F["val"].groupby("user_id").size().describe(percentiles=[0.5, 0.9, 0.95, 0.99]).round(1).to_dict(),
    }
    print("features", R["features"]["rows"], R["features"]["seconds"], "s", flush=True)

    def eval_data(ids, split):
        u = users[users["user_id"].isin(ids)][["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True)
        return EvalData(u, targets[targets["user_id"].isin(ids)], frozenset(unknown), m0.ranking, len(products), split)

    ev_in = eval_data(in_va, "inner_val")
    # ---- grid search per context version (inner validation only)
    grid = list(itertools.product(CFG["grid"]["learning_rate"], CFG["grid"]["num_leaves"], CFG["grid"]["min_data_in_leaf"]))
    R["grid"], best = {"A": {}, "B": {}}, {}
    for ver in ("A", "B"):
        cols = COLS[ver]
        for lr, nl, md in grid:
            key = f"lr={lr}|leaves={nl}|min_data={md}"
            tt = time.perf_counter()
            m = LambdaRanker(cols, {"learning_rate": lr, "num_leaves": nl, "min_data_in_leaf": md},
                             CFG["num_boost_round"], CFG["early_stopping_rounds"]).fit(F["inner_train"], targets, F["inner_val"], targets)
            train_s = time.perf_counter() - tt
            s, _ = evaluate(m.recommend(F["inner_val"], in_va, m0.ranking, k), ev_in, n_boot=CFG["n_boot_selection"], seed=seed)
            R["grid"][ver][key] = {"inner_val_ndcg@10": s["overall"]["ndcg@10"], "inner_val_recall@10": s["overall"]["recall@10"]["mean"],
                                   "best_iteration": m.info["best_iteration"], "train_seconds": round(train_s, 1), "data": m.info}
            print(f"{ver} {key:34s} ndcg@10 {s['overall']['ndcg@10']['mean']:.4f} iters {m.info['best_iteration']:4d} {train_s:6.1f}s", flush=True)
            if ver not in best or s["overall"]["ndcg@10"]["mean"] > best[ver][1]:
                best[ver] = (key, s["overall"]["ndcg@10"]["mean"], m)
    R["selected"] = {v: best[v][0] for v in best}

    # M1 on inner-val for reference (same users, no tuning involved)
    h_in = history_before_target(tables, users[users["user_id"].isin(in_va)], groups=("train",))
    s_m1_in, _ = evaluate(PersonalModel(0.8).recommend(h_in, in_va, m0.ranking, k), ev_in, n_boot=CFG["n_boot_selection"], seed=seed)
    R["inner_val_m1_reference_ndcg@10"] = s_m1_in["overall"]["ndcg@10"]

    # ---- external validation: one run per selected version + baselines
    ev_val = load_eval_data("val", fit_pct=CFG["fit_pct"], tables=tables)
    assert (ev_val.popularity_ranking == m0.ranking).all()
    h_val = history_before_target(tables, users, groups=("val",))
    cand_val = F["val"][["user_id", "product_id"]]
    results, per_user = {}, {}
    ART.mkdir(parents=True, exist_ok=True)
    for ver in ("A", "B"):
        m = best[ver][2]
        tt = time.perf_counter()
        recs = m.recommend(F["val"], val_ids, m0.ranking, k)
        infer_s = time.perf_counter() - tt
        s, p = evaluate(recs, ev_val, n_boot=nb, seed=seed, candidates=cand_val)
        path = ART / f"m3_{ver}.txt"
        m.booster.save_model(str(path), num_iteration=m.booster.best_iteration)
        s["model"] = {"selected": best[ver][0], "best_iteration": m.info["best_iteration"], "model_file_kb": round(path.stat().st_size / 1024, 1),
                      "inference_seconds_val": round(infer_s, 2), "importance_top": m.importance().head(12).round(1).to_dict("records")}
        results[f"M3_{ver}"], per_user[f"M3_{ver}"] = s, p
        save_run(s, p, {**CFG, "model": f"M3-{ver}", "selected": best[ver][0], "name": f"m3_{ver}_val"})
    for name, recs in (
        ("M0", m0.recommend(val_ids, k)),
        ("M1", PersonalModel(0.8).recommend(h_val, val_ids, m0.ranking, k)),
        ("M2_all", cf.recommend(h_val, val_ids, m0.ranking, k, weighting="recency", exclude_history=False)),
    ):
        s, p = evaluate(recs, ev_val, n_boot=nb, seed=seed, candidates=cand_val)
        results[name], per_user[name] = s, p
    R["validation"] = {
        "population": f"all validation users ({len(val_ids)})",
        "summary": {n: {"overall": s["overall"], "beyond_accuracy": s["beyond_accuracy"], "sources": s["sources"],
                        "segments": s["segments"], "candidate_stage": s.get("candidate_stage"),
                        "within_candidate_ranking": s.get("within_candidate_ranking"), "model": s.get("model")}
                    for n, s in results.items()},
        "paired": {
            "M3_A_minus_M1": paired_difference(per_user["M3_A"], per_user["M1"], CMP[:2], n_boot=nb, seed=seed),
            "M3_B_minus_M1": paired_difference(per_user["M3_B"], per_user["M1"], CMP[:2], n_boot=nb, seed=seed),
            "M3_B_minus_M3_A": paired_difference(per_user["M3_B"], per_user["M3_A"], CMP[:2], n_boot=nb, seed=seed),
            "M3_A_minus_M2_all": paired_difference(per_user["M3_A"], per_user["M2_all"], CMP[:2], n_boot=nb, seed=seed),
            "M3_A_minus_M0": paired_difference(per_user["M3_A"], per_user["M0"], CMP[:2], n_boot=nb, seed=seed),
        },
    }
    for ver in ("A", "B"):
        R["validation"]["paired"][f"M3_{ver}_minus_M1_by_history_bin"] = {
            lab: paired_difference(per_user[f"M3_{ver}"].loc[ids], per_user["M1"].loc[ids], ["ndcg@10"], n_boot=nb, seed=seed)
            for lab, ids in per_user["M1"].groupby("history_bin", observed=True).groups.items()
        }

    # ---- leakage checks on the real feature builder (validation users)
    tl = time.perf_counter()

    def fpipe(tb, us):
        fids = dev_train_users(us, CFG["fit_pct"])
        hf = history_before_target(tb, us[us["user_id"].isin(fids)], groups=("train",))
        c = ItemCF("conditional", 30, 100).fit(hf)
        v = pd.Index(us.loc[us["group"] == "val", "user_id"])
        return build_features(tb, us, v, fids, c, products, unknown, with_context=True)

    R["leakage_checks"] = {
        "2_target_perturbation_features": check_invariant_to_targets(fpipe, tables, users, n_products=len(products))["ok"],
        "target_order_context_perturbation_features": check_invariant_to_target_context(fpipe, tables, users)["ok"],
        "3_split_independence_features": check_split_independence(fpipe, tables, users, fit_user_ids=fit_ids.union(val_ids))["ok"],
    }
    R["leakage_seconds"] = round(time.perf_counter() - tl, 1)
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    (OUT / "05_m3.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("selected", R["selected"])
    for n, s in results.items():
        print(n, {m: round(s["overall"][m]["mean"], 4) for m in CMP})
    print("M3_A-M1", {kk: round(v, 4) for kk, v in R["validation"]["paired"]["M3_A_minus_M1"]["ndcg@10"].items() if kk != "n_users"})
    print("leakage", R["leakage_checks"], "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

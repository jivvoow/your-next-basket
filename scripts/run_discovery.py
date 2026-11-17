"""D-019: discovery-shelf model comparison (conditional vs cosine), selection on TRAIN 20%.

Usage: .venv/Scripts/python -u scripts/run_discovery.py
Outputs (local, D-004): reports/phase3/07_discovery.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.leakage import check_temporal
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import dev_train_users, history_before_target
from ynb.evaluation.bootstrap import bootstrap_ci, paired_difference
from ynb.evaluation.data import load_tables
from ynb.evaluation.diversity import exposure_concentration, pairwise_jaccard, within_list_diversity
from ynb.evaluation.metrics import candidate_recall
from ynb.evaluation.runner import EvalData, evaluate, save_run
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m2_itemcf import ItemCF

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/discovery_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"


def run_population(name, ids, users, targets, tables, models, m0, products, unknown, nb, seed):
    uu = users[users["user_id"].isin(ids)]
    hist = history_before_target(tables, uu, groups=tuple(sorted(set(uu["group"].astype(str)))))
    ev = EvalData(uu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True),
                  targets[targets["user_id"].isin(ids)], frozenset(unknown), m0.ranking, len(products), name)
    out, pu = {}, {}
    for v, spec in CFG["variants"].items():
        m = models[spec["similarity"]]
        t = time.perf_counter()
        shelf = m.recommend(hist, ev.user_index, m0.ranking, CFG["shelf_k"], weighting=spec["weighting"], exclude_history=True, lam=CFG["lambda"])
        cand = m.top_n(hist, ev.user_index, CFG["candidate_n"], spec["weighting"], exclude_history=True, lam=CFG["lambda"])
        secs = time.perf_counter() - t
        s, p = evaluate(shelf, ev, n_boot=nb, seed=seed)
        cr = bootstrap_ci(candidate_recall(cand, ev.targets, ev.user_index), ["candidate_recall_new"], n_boot=nb, seed=seed)
        out[v] = {
            "spec": spec,
            "new_recall@10": s["overall"]["recall_new@10"],
            "new_candidate_recall@100": cr["candidate_recall_new"],
            "fallback_share@10": s["overall"]["fallback_share@10"]["mean"],
            "catalog_coverage": s["beyond_accuracy"]["catalog_coverage"],
            "distinct_products": s["beyond_accuracy"]["distinct_products_recommended"],
            "share_top1pct_popular": s["beyond_accuracy"]["share_of_recs_in_top1pct_popular"],
            "mean_popularity_percentile": s["beyond_accuracy"]["mean_popularity_percentile"],
            **within_list_diversity(shelf, products),
            "pairwise_jaccard": pairwise_jaccard(shelf, CFG["jaccard_pairs"], seed),
            "exposure_top10_share": exposure_concentration(shelf, CFG["exposure_top"]),
            "duplicates": int(shelf.duplicated(["user_id", "product_id"]).sum()),
            "bought_items_in_shelf": int(shelf.merge(hist[["user_id", "product_id"]].drop_duplicates(), on=["user_id", "product_id"]).shape[0]),
            "seconds": round(secs, 1),
        }
        pu[v] = p
        if name == "val":
            save_run(s, p, {**CFG, "variant": v, "name": f"discovery_{v}_val"})
        print(f"  {name} {v}: new R@10 {out[v]['new_recall@10']['mean']:.4f} cand@100 {out[v]['new_candidate_recall@100']['mean']:.4f} "
              f"top1% {out[v]['share_top1pct_popular']:.3f} cov {out[v]['catalog_coverage']:.4f} jac {out[v]['pairwise_jaccard']}", flush=True)
    paired = {f"{v} - V1": paired_difference(pu[v], pu["V1"], ["recall_new@10"], n_boot=nb, seed=seed) for v in CFG["variants"] if v != "V1"}
    return out, paired, check_temporal(hist, users)["ok"]


def main() -> None:
    t0 = time.perf_counter()
    nb, seed = CFG["n_boot"], CFG["seed"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    fit_ids = dev_train_users(users, 20)
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    models = {s: ItemCF(s, CFG["min_support"], CFG["n_neighbors"]).fit(h_fit) for s in {v["similarity"] for v in CFG["variants"].values()}}
    R = {"config": CFG}

    print("== selection: train 20%", flush=True)
    sel, sel_paired, ok1 = run_population("train_sample", fit_ids, users, targets, tables, models, m0, products, unknown, nb, seed)
    floor = 0.80 * sel["V1"]["new_recall@10"]["mean"]
    eligible = [v for v in sel if sel[v]["new_recall@10"]["mean"] >= floor]
    chosen = min(eligible, key=lambda v: sel[v]["share_top1pct_popular"]) if eligible else "V1"
    R["selection"] = {"results": sel, "paired_vs_V1": sel_paired, "floor_new_recall@10": floor,
                      "eligible": eligible, "chosen": chosen, "temporal_ok": ok1}

    print("== final comparison: validation", flush=True)
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"])
    vr, v_paired, ok2 = run_population("val", val_ids, users, targets, tables, models, m0, products, unknown, nb, seed)
    R["validation"] = {"results": vr, "paired_vs_V1": v_paired, "temporal_ok": ok2,
                       "note": "final comparison only; selection was made on train 20%"}
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    (OUT / "07_discovery.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("chosen", chosen, "eligible", eligible, "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

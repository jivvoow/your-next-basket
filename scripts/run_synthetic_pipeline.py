"""Phase 4-0: generate synthetic data (D-021) and run the EXISTING pipeline on it.

Every file opened during the run is recorded with a Python audit hook; the run
fails if any path under data/ outside data/synthetic/ (i.e. real Instacart data
or its derivatives) is opened.

Usage: .venv/Scripts/python -u scripts/run_synthetic_pipeline.py
Outputs (regenerable, git-ignored): data/synthetic/{raw,interim,processed}/,
    reports/synthetic/04_0_pipeline.json, reports/synthetic/runs/
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = (ROOT / "data").resolve()
SYN = (DATA / "synthetic").resolve()
OPENED: list[str] = []


def _audit(event, args):
    if event == "open" and args and isinstance(args[0], (str, bytes, Path)):
        try:
            p = Path(args[0] if not isinstance(args[0], bytes) else args[0].decode()).resolve()
        except Exception:
            return
        if DATA in p.parents or p == DATA:
            OPENED.append(str(p))


sys.addaudithook(_audit)

import itertools  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ynb.data.convert import cast_lossless, sha256_file, write_parquet_verified  # noqa: E402
from ynb.data.interim import load_interim  # noqa: E402
from ynb.data.leakage import (  # noqa: E402
    check_invariant_to_target_context,
    check_invariant_to_targets,
    check_split_independence,
    check_split_overlap,
    check_temporal,
    check_unlabeled_excluded,
    probe_product_counts,
)
from ynb.data.profile import eval_set_structure, fk_coverage, key_uniqueness  # noqa: E402
from ynb.data.quality import reordered_consistency  # noqa: E402
from ynb.data.raw import RAW_FILES, load_raw  # noqa: E402
from ynb.data.schema import COMPACT_DTYPES  # noqa: E402
from ynb.data.split import (  # noqa: E402
    Tables,
    add_sample_bucket,
    add_target_summary,
    build_targets,
    build_users,
    history_before_target,
    load_sample_config,
    load_split_config,
    stable_bucket,
)
from ynb.evaluation.bootstrap import paired_difference  # noqa: E402
from ynb.evaluation.data import load_tables  # noqa: E402
from ynb.evaluation.diversity import exposure_concentration, pairwise_jaccard, within_list_diversity  # noqa: E402
from ynb.evaluation.runner import EvalData, evaluate, save_run  # noqa: E402
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features  # noqa: E402
from ynb.models.m0_popularity import PopularityModel  # noqa: E402
from ynb.models.m1_personal import PersonalModel  # noqa: E402
from ynb.models.m2_itemcf import ItemCF  # noqa: E402
from ynb.models.m3_ranker import LambdaRanker  # noqa: E402
from ynb.synthetic.generate import Generator, load_config, write_tables  # noqa: E402

RAW, INTERIM, PROCESSED = SYN / "raw", SYN / "interim", SYN / "processed"

# Guard 2: default (real-data) locations become a sentinel that does not exist, so any
# code path that silently falls back to a default real-data directory fails loudly.
# (The audit hook above cannot see parquet reads done inside pyarrow's C++ layer.)
import ynb.data.interim as _interim_mod  # noqa: E402
import ynb.data.raw as _raw_mod  # noqa: E402

_SENTINEL = ROOT / "__real_data_blocked__"
_raw_mod.DEFAULT_RAW_DIR = _SENTINEL
_interim_mod.DEFAULT_INTERIM_DIR = _SENTINEL
REPORT = ROOT / "reports" / "synthetic"
LAMBDA_GRID = [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0]  # same grid as D-013 (design decision)
M3_GRID = list(itertools.product([0.05, 0.1], [31, 63], [50, 200]))  # same grid as D-016
CMP = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]


def main() -> None:
    t0 = time.perf_counter()
    cfg = load_config()
    R: dict = {"dataset": "synthetic", "synthetic_version": cfg["version"], "seed": cfg["seed"],
               "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "timings": {}}

    # 1. generate
    t = time.perf_counter()
    tables_raw = Generator(cfg).generate()
    write_tables(tables_raw, RAW)
    R["raw_sha256"] = {n: sha256_file(RAW / f"{n}.csv") for n in RAW_FILES}
    R["raw_rows"] = {n: int(len(df)) for n, df in tables_raw.items()}
    R["timings"]["generate_s"] = round(time.perf_counter() - t, 1)

    # 2. convert (same lossless code as Phase 2-2)
    for name in RAW_FILES:
        write_parquet_verified(cast_lossless(load_raw(name, RAW), COMPACT_DTYPES[name]), INTERIM / f"{name}.parquet")

    # 3. structure / quality checks (Phase 2-1, 2-3 code)
    o = load_interim("orders", INTERIM)
    prior, train = load_interim("order_products__prior", INTERIM), load_interim("order_products__train", INTERIM)
    products = load_interim("products", INTERIM)
    R["structure"] = {
        "eval_set": eval_set_structure(o),
        "keys_unique": all(key_uniqueness(df, k)["unique"] for df, k in ((o, ["order_id"]), (prior, ["order_id", "product_id"]), (train, ["order_id", "product_id"]), (products, ["product_id"]))),
        "fk_ok": all(fk_coverage(c, pnt)["ok"] for c, pnt in ((prior["product_id"], products["product_id"]), (train["product_id"], products["product_id"]), (prior["order_id"], o["order_id"]))),
        "reordered_consistency": reordered_consistency(o, prior, train),
    }

    # 4. split + targets + leakage checks 1-5 (Phase 2-4 code, same salts)
    tables = load_tables(INTERIM)
    users = add_sample_bucket(build_users(tables, load_split_config()), load_sample_config())
    users_again = add_sample_bucket(build_users(tables, load_split_config()), load_sample_config())
    targets = build_targets(tables, users)
    users = add_target_summary(users, targets)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    users.to_parquet(PROCESSED / "users.parquet", index=False)
    targets.to_parquet(PROCESSED / "targets.parquet", index=False)
    SYN_MANIFEST = PROCESSED / "_manifest.json"
    SYN_MANIFEST.write_text(json.dumps({"dataset": "synthetic", "version": cfg["version"], "seed": cfg["seed"],
                                        "raw_sha256": R["raw_sha256"], "config_file": "configs/synthetic.json"}, indent=2), encoding="utf-8")
    R["split"] = {"group_counts": users["group"].value_counts().astype(int).to_dict(),
                  "reproducible": users.drop(columns=["target_size", "target_n_repeat", "target_n_new"]).equals(users_again),
                  "target_repeat_share": round(float(targets["is_repeat"].mean()), 4)}
    hist_all = history_before_target(tables, users)
    R["leakage_split"] = {
        "1_temporal": check_temporal(hist_all, users)["ok"],
        "2_label_perturbation": check_invariant_to_targets(probe_product_counts, tables, users, len(products))["ok"],
        "3_split_independence": check_split_independence(probe_product_counts, tables, users)["ok"],
        "4_split_overlap": check_split_overlap(users, tables.orders)["ok"],
        "5_unlabeled_excluded": check_unlabeled_excluded(users, targets, tables.orders)["ok"],
    }

    # 5. models — all fitted on SYNTHETIC train users (small dataset: 100% of train group)
    t = time.perf_counter()
    train_ids = pd.Index(users.loc[users["group"] == "train", "user_id"]).sort_values()
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    h_tr = history_before_target(tables, users[users["user_id"].isin(train_ids)], groups=("train",))
    h_val = history_before_target(tables, users, groups=("val",))
    m0 = PopularityModel().fit(h_tr)
    unknown: set[int] = set()

    def ev_for(ids, split):
        u = users[users["user_id"].isin(ids)][["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True)
        return EvalData(u, targets[targets["user_id"].isin(ids)], frozenset(), m0.ranking, len(products), split)

    ev_tr, ev_val = ev_for(train_ids, "train_synthetic"), ev_for(val_ids, "val")
    # 5a. M1 lambda re-selected on synthetic train targets (D-013 rule)
    lam_curve = {lam: evaluate(PersonalModel(lam).recommend(h_tr, train_ids, m0.ranking, 10), ev_tr, n_boot=200)[0]["overall"]["ndcg@10"]["mean"] for lam in LAMBDA_GRID}
    lam = max(LAMBDA_GRID, key=lambda x: lam_curve[x])
    # 5b. M2: cosine + recency for the discovery shelf (D-019), conditional for M3 candidates (D-015)
    cos = ItemCF("cosine", 30, 100).fit(h_tr)
    cond = ItemCF("conditional", 30, 100).fit(h_tr)
    # 5c. M3-B on inner split of synthetic train users (D-016 procedure, same grid)
    b = stable_bucket(train_ids, "ynb-inner-v1", 100)
    in_tr, in_va = pd.Index(train_ids[b < 80]), pd.Index(train_ids[b >= 80])
    F = {n: build_features(tables, users, ids, train_ids, cond, products, unknown, True) for n, ids in (("in_tr", in_tr), ("in_va", in_va), ("val", val_ids))}
    ev_in = ev_for(in_va, "inner_val")
    cols = BASE_FEATURES + CONTEXT_FEATURES
    best = None
    grid_res = {}
    for lr, nl, md in M3_GRID:
        m = LambdaRanker(cols, {"learning_rate": lr, "num_leaves": nl, "min_data_in_leaf": md}, 1000, 50).fit(F["in_tr"], targets, F["in_va"], targets)
        s = evaluate(m.recommend(F["in_va"], in_va, m0.ranking, 10), ev_in, n_boot=200)[0]["overall"]["ndcg@10"]["mean"]
        grid_res[f"lr={lr}|leaves={nl}|min_data={md}"] = round(s, 4)
        if best is None or s > best[1]:
            best = (f"lr={lr}|leaves={nl}|min_data={md}", s, m)
    R["timings"]["models_s"] = round(time.perf_counter() - t, 1)
    R["model_selection"] = {"lambda_curve_ndcg@10": {str(k): round(v, 4) for k, v in lam_curve.items()}, "selected_lambda": lam,
                            "m3_grid_inner_val_ndcg@10": grid_res, "m3_selected": best[0],
                            "cosine_products_in_matrix": int(len(cos.products)), "fit_population": f"synthetic train group ({len(train_ids)} users)"}

    # 6. evaluation on synthetic validation
    lists = {
        "M0": m0.recommend(val_ids, 10),
        "M1": PersonalModel(lam).recommend(h_val, val_ids, m0.ranking, 10),
        "M2_new_cosine": cos.recommend(h_val, val_ids, m0.ranking, 10, weighting="recency", exclude_history=True, lam=lam),
        "M2_new_conditional": cond.recommend(h_val, val_ids, m0.ranking, 10, weighting="recency", exclude_history=True, lam=lam),
        "M3_B": best[2].recommend(F["val"], val_ids, m0.ranking, 10),
    }
    res, pu = {}, {}
    for name, recs in lists.items():
        s, p = evaluate(recs, ev_val, n_boot=1000, seed=0)
        res[name] = {"overall": {k: s["overall"][k] for k in CMP + ["precision@10", "hit@10", "fallback_share@10"]},
                     "beyond_accuracy": s["beyond_accuracy"], "sources": s["sources"]["share_of_top_k_rows"],
                     **within_list_diversity(recs, products), "pairwise_jaccard": pairwise_jaccard(recs), "exposure_top10_share": exposure_concentration(recs)}
        pu[name] = p
        save_run(s, p, {"dataset": "synthetic", "model": name, "name": f"synthetic_{name}_val"}, runs_dir=REPORT / "runs", data_manifest=SYN_MANIFEST)
    R["validation"] = {"population": f"synthetic validation users ({len(val_ids)})", "results": res,
                       "paired": {"M1 - M0": paired_difference(pu["M1"], pu["M0"], CMP[:2]),
                                  "M3_B - M1": paired_difference(pu["M3_B"], pu["M1"], CMP[:2]),
                                  "M2_new_cosine - M1 (new items)": paired_difference(pu["M2_new_cosine"], pu["M1"], ["recall_new@10"])}}

    # 7. feature-level leakage checks on synthetic data (D-016 checks)
    def fpipe(tb, us):
        tr = pd.Index(us.loc[us["group"] == "train", "user_id"])
        c = ItemCF("conditional", 30, 100).fit(history_before_target(tb, us[us["user_id"].isin(tr)], groups=("train",)))
        return build_features(tb, us, pd.Index(us.loc[us["group"] == "val", "user_id"]), tr, c, products, unknown, True)

    R["leakage_features"] = {
        "target_perturbation": check_invariant_to_targets(fpipe, tables, users, len(products))["ok"],
        "target_order_context": check_invariant_to_target_context(fpipe, tables, users)["ok"],
        "split_independence": check_split_independence(fpipe, tables, users, fit_user_ids=train_ids.union(val_ids))["ok"],
    }

    # 8. real-data access audit
    outside = sorted({p for p in OPENED if SYN not in Path(p).parents})
    R["real_data_access"] = {
        "files_opened_under_data": len(set(OPENED)), "outside_data_synthetic": outside, "ok": not outside,
        "default_paths_blocked": str(_SENTINEL),
        "limitation": "audit hook sees Python-level opens only; parquet reads in pyarrow C++ are covered by explicit paths + sentinel defaults",
    }
    R["timings"]["total_s"] = round(time.perf_counter() - t0, 1)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / "04_0_pipeline.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("split", R["split"]["group_counts"], "| leakage", R["leakage_split"], R["leakage_features"])
    print("lambda", lam, "| m3", best[0], "| real data access ok:", R["real_data_access"]["ok"])
    for n, v in res.items():
        print(f"{n:20s}", {k: round(v["overall"][k]["mean"], 4) for k in CMP}, "top1%", v["beyond_accuracy"]["share_of_recs_in_top1pct_popular"])
    print("total", R["timings"]["total_s"], "s")
    if outside:
        raise SystemExit("REAL DATA ACCESSED — see real_data_access")


if __name__ == "__main__":
    main()

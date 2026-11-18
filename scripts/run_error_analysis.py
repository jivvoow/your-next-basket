"""Phase 3-9: error analysis on the Train 20% development models (pre-registered: configs/experiments/error_analysis_v1.json).

Usage: .venv/Scripts/python -u scripts/run_error_analysis.py
Outputs (local only, D-004): reports/phase3/10_error_analysis.json
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import dev_train_users, history_before_target, history_orders, stable_bucket
from ynb.evaluation.data import load_tables
from ynb.evaluation.runner import EvalData, evaluate
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features, features_from_history, product_stats
from ynb.models.m0_popularity import PopularityModel
from ynb.models.m1_personal import PersonalModel, score_history
from ynb.models.m2_itemcf import ItemCF
from ynb.models.m3_ranker import LambdaRanker

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/error_analysis_v1.json").read_text(encoding="utf-8"))
C4 = json.loads((ROOT / "configs/experiments/c4_scale_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3" / "10_error_analysis.json"
K = 10
MODELS = ["M0", "M1", "M2_discovery", "M3_B"]


def desc(pu: pd.DataFrame, by: pd.Series, metrics=("ndcg@10", "recall@10")) -> dict:
    out = {}
    for lab, idx in pu.groupby(by, observed=True).groups.items():
        g = pu.loc[idx]
        out[str(lab)] = {"users": int(len(g))}
        for m in metrics:
            v = g[m].dropna()
            out[str(lab)][m] = {"mean": float(v.mean()), "ci95": float(1.96 * v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else None}
    return out


def full_rank(scores: pd.DataFrame) -> pd.DataFrame:
    """user_id, product_id, score -> + rank (score desc, product_id asc)."""
    s = scores.sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
    s["rank"] = s.groupby("user_id").cumcount() + 1
    return s


def main() -> None:
    t0 = time.perf_counter()
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    mc = C4["models"]

    # ---------------- models (identical to c4_scale_v1 level 20)
    fit_ids = dev_train_users(users, 20)
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values()
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    vu = users[users["user_id"].isin(val_ids)]
    ev = EvalData(vu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True), targets[targets["user_id"].isin(val_ids)],
                  frozenset(unknown), m0.ranking, len(products), "val")
    tv = targets[targets["user_id"].isin(val_ids)]
    h_val = history_before_target(tables, users, groups=("val",))
    ho_val = history_orders(tables, users, groups=("val",))
    lam = mc["M1"]["lambda"]
    recs = {"M0": m0.recommend(val_ids, K), "M1": PersonalModel(lam).recommend(h_val, val_ids, m0.ranking, K)}
    d = mc["M2_discovery"]
    cos = ItemCF(d["similarity"], d["min_support"], d["n_neighbors"]).fit(h_fit)
    recs["M2_discovery"] = cos.recommend(h_val, val_ids, m0.ranking, K, weighting=d["weighting"], exclude_history=True, lam=d["lambda"])
    m3 = mc["M3_B"]
    b = stable_bucket(fit_ids, m3["inner_split"]["salt"], 100)
    in_tr = pd.Index(fit_ids[b < m3["inner_split"]["train_pct"]]).sort_values()
    in_va = pd.Index(fit_ids[b >= m3["inner_split"]["train_pct"]]).sort_values()
    cf = ItemCF("conditional", 30, 100).fit(h_fit)
    cols = BASE_FEATURES + CONTEXT_FEATURES
    F = {n: build_features(tables, users, ids, fit_ids, cf, products, unknown, with_context=True) for n, ids in (("inner_train", in_tr), ("inner_val", in_va), ("val", val_ids))}
    ranker = LambdaRanker(cols, m3["params"], m3["num_boost_round"], m3["early_stopping_rounds"]).fit(F["inner_train"], targets, F["inner_val"], targets)
    del F["inner_train"], F["inner_val"]
    recs["M3_B"] = ranker.recommend(F["val"], val_ids, m0.ranking, K)
    R: dict = {"config": CFG, "models": {"m3_best_iteration": ranker.info["best_iteration"]}}

    PU = {m: evaluate(r, ev, n_boot=200, seed=0)[1] for m, r in recs.items()}
    R["overall"] = {m: {k: float(PU[m][k].mean()) for k in ("ndcg@10", "recall@10")} for m in MODELS}
    print("overall", R["overall"], flush=True)

    # ---------------- 1. segments
    base = PU["M1"][["history_bin", "basket_bin", "n_targets_repeat", "n_targets_new"]].copy()
    base["target_mix"] = np.where(base["n_targets_new"] == 0, "all_repeat", np.where(base["n_targets_repeat"] == 0, "all_new", "mixed"))
    lines = h_val.groupby("user_id").size()
    distinct = h_val.groupby("user_id")["product_id"].nunique()
    variety = (distinct / lines).reindex(base.index)
    base["variety"] = pd.qcut(variety, 3, labels=["low (re-buys)", "mid", "high (varied)"])
    cad = ho_val.groupby("user_id")["days_since_prior_order"].median().reindex(base.index)
    base["cadence"] = pd.cut(cad, [-0.1, 7, 14, 29, 30.1], labels=["<=7d", "8-14d", "15-29d", "30d (cap)"])
    R["segments"] = {g: {m: desc(PU[m], base[g]) for m in MODELS} for g in ("history_bin", "basket_bin", "target_mix", "variety", "cadence")}
    R["segment_sizes"] = {g: base[g].value_counts().astype(int).to_dict() for g in ("target_mix", "variety", "cadence")}

    # ---------------- 2. failures (M1, M3_B)
    rep_t = tv[tv["is_repeat"] == 1][["user_id", "product_id"]]
    sh = score_history(h_val, lam)
    full = {"M1": full_rank(sh[["user_id", "product_id", "score"]]),
            "M3_B": full_rank(F["val"][["user_id", "product_id"]].assign(score=ranker.score(F["val"])))}
    sh_idx = sh.set_index(["user_id", "product_id"])
    fail = {}
    for m in ("M1", "M3_B"):
        pu = PU[m]
        failed = pu.index[pu["ndcg@10"] == 0]
        best = rep_t.merge(full[m][["user_id", "product_id", "rank"]], on=["user_id", "product_id"], how="left").sort_values("rank").groupby("user_id").head(1).set_index("user_id")
        f = pd.DataFrame(index=failed)
        f["has_repeat"] = pu.loc[failed, "n_targets_repeat"] > 0
        f["best_rank"] = best["rank"].reindex(failed)
        f["type"] = np.select(
            [~f["has_repeat"], f["best_rank"].between(11, 20), f["best_rank"].between(21, 50)],
            ["F1_all_new", "F2_near_miss", "F3_far_miss"], default="F4_weak_signal")
        bp = best.reindex(failed)[["product_id"]].dropna().astype(int)
        prof = sh_idx.reindex(list(zip(bp.index, bp["product_id"])))[["freq", "orders_since_last", "n_orders"]]
        prof.index = bp.index
        f = f.join(prof)
        ok = pu.index[pu["ndcg@10"] > 0]
        fail[m] = {
            "fail_share": float(len(failed) / len(pu)), "failed_users": int(len(failed)),
            "types": {t: {"users": int(n), "share_of_failures": float(n / len(failed))} for t, n in f["type"].value_counts().items()},
            "profile_failed_vs_hit": {
                "n_prior_orders_median": [float(vu.set_index("user_id").loc[failed, "n_prior_orders"].median()), float(vu.set_index("user_id").loc[ok, "n_prior_orders"].median())],
                "target_size_median": [float(pu.loc[failed, "n_targets"].median()), float(pu.loc[ok, "n_targets"].median())],
                "new_share_mean": [float((pu.loc[failed, "n_targets_new"] / pu.loc[failed, "n_targets"]).mean()), float((pu.loc[ok, "n_targets_new"] / pu.loc[ok, "n_targets"]).mean())],
            },
            "best_target_repeat_item_in_F2_F4": {
                t: {"bought_once_share": float((f.loc[f["type"] == t, "freq"] == 1).mean()), "freq_median": float(f.loc[f["type"] == t, "freq"].median()),
                    "orders_since_last_median": float(f.loc[f["type"] == t, "orders_since_last"].median())}
                for t in ("F2_near_miss", "F3_far_miss", "F4_weak_signal") if (f["type"] == t).any()
            },
            "short_history_share_of_failures": float((vu.set_index("user_id").loc[failed, "n_prior_orders"] <= 5).mean()),
        }
    both = PU["M1"].index[(PU["M1"]["ndcg@10"] == 0) & (PU["M3_B"]["ndcg@10"] == 0)]
    fail["both_fail_share"] = float(len(both) / len(PU["M1"]))
    fail["M3_rescues_M1_fail"] = float(((PU["M1"]["ndcg@10"] == 0) & (PU["M3_B"]["ndcg@10"] > 0)).mean())
    fail["M3_loses_M1_hit"] = float(((PU["M1"]["ndcg@10"] > 0) & (PU["M3_B"]["ndcg@10"] == 0)).mean())
    R["failures"] = fail
    print("failures", {m: (round(fail[m]["fail_share"], 4), {t: round(v["share_of_failures"], 3) for t, v in fail[m]["types"].items()}) for m in ("M1", "M3_B")}, flush=True)

    # ---------------- 3. popularity
    n_prod = len(products)
    prank = pd.Series(np.arange(1, len(m0.ranking) + 1), index=m0.ranking)
    def bucket(pids: pd.Series) -> pd.Series:
        r = pids.map(prank)
        return pd.cut(r, [0, 0.01 * n_prod, 0.10 * n_prod, 0.50 * n_prod, n_prod + 1], labels=["top1%", "1-10%", "10-50%", "50-100%"]).cat.add_categories("unseen").fillna("unseen")
    tb = tv.assign(bucket=bucket(tv["product_id"]))
    pop = {"target_items_share": tb["bucket"].value_counts(normalize=True).astype(float).to_dict(), "models": {}}
    for m in MODELS:
        r = recs[m][recs[m]["rank"] <= K]
        hit = tb.merge(r[["user_id", "product_id"]].assign(hit=True), on=["user_id", "product_id"], how="left")
        hit["hit"] = hit["hit"].fillna(False).astype(bool)
        pop["models"][m] = {"recs_share": bucket(r["product_id"]).value_counts(normalize=True).astype(float).to_dict(),
                            "hit_rate_by_bucket": hit.groupby("bucket", observed=False)["hit"].mean().astype(float).to_dict(),
                            "hit_rate_by_bucket_new_items": hit[hit["is_repeat"] == 0].groupby("bucket", observed=False)["hit"].mean().astype(float).to_dict()}
    R["popularity"] = pop

    # ---------------- 4. new items
    nt = tv[tv["is_repeat"] == 0][["user_id", "product_id"]].copy()
    seen = set(h_fit["product_id"].unique())
    nt["cold"] = ~nt["product_id"].isin(seen)
    c_m2 = cos.top_n(h_val, val_ids, 100, d["weighting"], exclude_history=True, lam=d["lambda"])[["user_id", "product_id"]].assign(in_m2c=True)
    c_m3 = F["val"].loc[F["val"]["src_personal"] == 0, ["user_id", "product_id"]].assign(in_m3c=True)
    nt = nt.merge(c_m2, on=["user_id", "product_id"], how="left").merge(c_m3, on=["user_id", "product_id"], how="left")
    for m in ("M2_discovery", "M3_B"):
        nt = nt.merge(recs[m][recs[m]["rank"] <= K][["user_id", "product_id"]].assign(**{f"hit_{m}": True}), on=["user_id", "product_id"], how="left")
    nt = nt.fillna({"in_m2c": False, "in_m3c": False, "hit_M2_discovery": False, "hit_M3_B": False}).infer_objects(copy=False)
    def states(cand: str, hitc: str) -> dict:
        st = np.select([nt[hitc], nt["cold"], ~nt[cand]], ["hit", "cold", "candidate_miss"], default="ranking_miss")
        return pd.Series(st).value_counts(normalize=True).astype(float).to_dict()
    R["new_items"] = {"new_target_items": int(len(nt)), "users_with_new_items": int(nt["user_id"].nunique()),
                      "cold_share": float(nt["cold"].mean()),
                      "M2_discovery": states("in_m2c", "hit_M2_discovery"), "M3_B": states("in_m3c", "hit_M3_B"),
                      "unknown_category": {m: float(PU[m].loc[PU[m]["n_targets_unknown"] > 0, "recall_unknown@10"].mean()) if "recall_unknown@10" in PU[m] else None for m in MODELS},
                      "unknown_target_share": float(tv["product_id"].isin(unknown).mean())}
    print("new items", {k: v for k, v in R["new_items"].items() if k in ("cold_share", "M2_discovery", "M3_B")}, flush=True)

    # ---------------- 5. cold-start simulation
    long_ids = pd.Index(vu.loc[vu["n_prior_orders"] >= 6, "user_id"]).sort_values()
    lu = vu[vu["user_id"].isin(long_ids)]
    ev_l = EvalData(lu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True), targets[targets["user_id"].isin(long_ids)], frozenset(unknown), m0.ranking, len(products), "val")
    pstats, p_dow, p_hour = product_stats(tables, users, fit_ids, products, unknown)
    hl, hol = h_val[h_val["user_id"].isin(long_ids)], ho_val[ho_val["user_id"].isin(long_ids)]
    cold = {}
    for kk in CFG["analyses"]["5_cold_start_simulation"]["truncate_to_first_k_orders"] + ["full"]:
        h = hl if kk == "full" else hl[hl["order_number"] <= kk]
        ho = hol if kk == "full" else hol[hol["order_number"] <= kk]
        rr = {"M0": m0.recommend(long_ids, K), "M1": PersonalModel(lam).recommend(h, long_ids, m0.ranking, K),
              "M2_discovery": cos.recommend(h, long_ids, m0.ranking, K, weighting=d["weighting"], exclude_history=True, lam=d["lambda"])}
        fh = features_from_history(h, ho, long_ids, cf, pstats, p_dow, p_hour, True)
        rr["M3_B"] = ranker.recommend(fh, long_ids, m0.ranking, K)
        cold[str(kk)] = {}
        for m, r in rr.items():
            p = evaluate(r, ev_l, n_boot=200, seed=0)[1]
            cold[str(kk)][m] = {x: float(p[x].mean()) for x in ("ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10")}
        print("cold", kk, {m: round(v["ndcg@10"], 4) for m, v in cold[str(kk)].items()}, flush=True)
    R["cold_start"] = {"users": int(len(long_ids)), "results": cold}

    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    OUT.write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("done", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

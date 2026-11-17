"""Phase 3-4: M2 Item-CF (D-014) — 6 combinations selected on TRAIN 20%, then one validation run.

Usage: .venv/Scripts/python scripts/run_m2.py
Outputs (local, D-004): reports/phase3/runs/<id>/, reports/phase3/03_m2.json, figures/m2_combinations.png
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from ynb.data.interim import load_interim  # noqa: E402
from ynb.data.leakage import check_invariant_to_targets, check_split_independence, check_temporal  # noqa: E402
from ynb.data.rules import unknown_category_product_ids  # noqa: E402
from ynb.data.split import dev_train_users, history_before_target  # noqa: E402
from ynb.evaluation.bootstrap import bootstrap_ci, paired_difference  # noqa: E402
from ynb.evaluation.data import load_eval_data, load_tables  # noqa: E402
from ynb.evaluation.metrics import candidate_recall  # noqa: E402
from ynb.evaluation.runner import EvalData, evaluate, save_run  # noqa: E402
from ynb.models.explain import explain_row  # noqa: E402
from ynb.models.m0_popularity import PopularityModel  # noqa: E402
from ynb.models.m1_personal import PersonalModel  # noqa: E402
from ynb.models.m2_itemcf import ItemCF  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/m2_itemcf_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"
C_BLUE, SURFACE, INK, INK2, MUTED, GRID, AXIS = "#2a78d6", "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"
NS = [50, 100, 200]


def frame_sha(df: pd.DataFrame) -> str:
    return hashlib.sha256(pd.util.hash_pandas_object(df.reset_index(drop=True), index=False).values.tobytes()).hexdigest()


def new_candidate_recall(model, hist, users, targets, weighting, lam, nb, seed) -> dict:
    top = model.top_n(hist, users, max(NS), weighting, exclude_history=True, lam=lam)
    out = {}
    for n in NS:
        cr = candidate_recall(top[top["rank"] <= n], targets, users)
        out[n] = bootstrap_ci(cr, ["candidate_recall_new"], n_boot=nb, seed=seed)["candidate_recall_new"]
    return out, top


def main() -> None:
    t0 = time.perf_counter()
    pct, k, nb, seed, lam = CFG["fit_pct"], CFG["k"], CFG["n_boot"], CFG["seed"], CFG["recency_lambda"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    names = products.set_index("product_id")["product_name"].to_dict()
    unknown = frozenset(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    fit_ids = dev_train_users(users, pct)
    fit_users = users[users["user_id"].isin(fit_ids)]
    h_fit = history_before_target(tables, fit_users, groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    ev_fit = EvalData(fit_users[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True),
                      targets[targets["user_id"].isin(fit_ids)], unknown, m0.ranking, len(products), "train_sample")
    R: dict = {"config": CFG, "fit_users": int(len(fit_ids)), "combos": {}, "fit": {}}

    # ---- fixed-condition checks on the fit data
    target_orders = set(users["target_order_id"])
    R["checks"] = {
        "fit_history_rows_from_target_orders": int(h_fit["order_id"].isin(target_orders).sum()),
        "fit_history_users_outside_train_sample": int((~h_fit["user_id"].isin(fit_ids)).sum()),
        "temporal_fit_history": check_temporal(h_fit, users)["ok"],
    }

    models = {}
    for sim in CFG["similarities"]:
        t = time.perf_counter()
        m = ItemCF(sim, CFG["min_support"], CFG["n_neighbors"]).fit(h_fit)
        models[sim] = m
        R["fit"][sim] = {
            "products_in_matrix": int(len(m.products)), "baskets": m.n_baskets, "stored_neighbor_pairs": int(m.S.nnz),
            "self_neighbors": int(m.S.diagonal().sum() != 0), "max_neighbors_per_product": int(m.S.getnnz(axis=1).max()),
            "matrix_mb": round((m.S.data.nbytes + m.S.indices.nbytes + m.S.indptr.nbytes) / 1024**2, 2),
            "seconds": round(time.perf_counter() - t, 1), **m.timings,
        }
        for w in CFG["weightings"]:
            key = f"{sim}|{w}"
            t = time.perf_counter()
            recs_all = m.recommend(h_fit, ev_fit.user_index, m0.ranking, k, weighting=w, exclude_history=False, lam=lam)
            s_all, _ = evaluate(recs_all, ev_fit, n_boot=nb, seed=seed)
            t_all = time.perf_counter() - t
            t = time.perf_counter()
            cand, _ = new_candidate_recall(m, h_fit, ev_fit.user_index, ev_fit.targets, w, lam, nb, seed)
            t_new = time.perf_counter() - t
            recs_new = m.recommend(h_fit, ev_fit.user_index, m0.ranking, k, weighting=w, exclude_history=True, lam=lam)
            s_new, _ = evaluate(recs_new, ev_fit, n_boot=200, seed=seed)
            R["combos"][key] = {
                "m2_all": {x: s_all["overall"][x] for x in ("ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10", "fallback_share@10")},
                "m2_all_beyond": s_all["beyond_accuracy"],
                "m2_new_candidate_recall_new": {str(n): v for n, v in cand.items()},
                "m2_new_top10": {x: s_new["overall"][x]["mean"] for x in ("ndcg@10", "recall_new@10", "recall_new_model@10", "fallback_share@10")},
                "m2_new_beyond": s_new["beyond_accuracy"],
                "seconds_m2_all_recommend_eval": round(t_all, 1),
                "seconds_m2_new_top200": round(t_new, 1),
            }
            print(f"{key:22s} all ndcg@10 {s_all['overall']['ndcg@10']['mean']:.4f} | new cand@100 {cand[100]['mean']:.4f}", flush=True)

    best_all = max(R["combos"], key=lambda c: R["combos"][c]["m2_all"]["ndcg@10"]["mean"])
    best_new = max(R["combos"], key=lambda c: R["combos"][c]["m2_new_candidate_recall_new"]["100"]["mean"])
    R["selected"] = {"m2_all": best_all, "m2_new": best_new, "same_configuration": best_all == best_new}

    # ---- reproducibility: every combination recomputed on a 2,000-user subset
    sub = ev_fit.user_index[:2000]
    R["reproducibility"] = {}
    for key in R["combos"]:
        sim, w = key.split("|")
        a = models[sim].recommend(h_fit, sub, m0.ranking, k, weighting=w, exclude_history=True, lam=lam)
        b = ItemCF(sim, CFG["min_support"], CFG["n_neighbors"]).fit(h_fit).recommend(h_fit, sub, m0.ranking, k, weighting=w, exclude_history=True, lam=lam)
        R["reproducibility"][key] = frame_sha(a) == frame_sha(b)

    # ---- validation (selected configs only, evaluated once)
    ev_val = load_eval_data("val", fit_pct=pct, tables=tables)
    h_val = history_before_target(tables, users, groups=("val",))
    vu = ev_val.user_index
    sa, wa = best_all.split("|")
    sn, wn = best_new.split("|")
    recs_all = models[sa].recommend(h_val, vu, m0.ranking, k, weighting=wa, exclude_history=False, lam=lam)
    cand_val = models[sn].top_n(h_val, vu, max(NS), wn, exclude_history=True, lam=lam)
    recs_new = models[sn].recommend(h_val, vu, m0.ranking, k, weighting=wn, exclude_history=True, lam=lam)
    s_all, p_all = evaluate(recs_all, ev_val, n_boot=nb, seed=seed)
    s_new, p_new = evaluate(recs_new, ev_val, n_boot=nb, seed=seed, candidates=cand_val[cand_val["rank"] <= 100])
    s_new["role_note"] = "M2-new: never-bought products only (incl. fallback). Candidate generator for new items; not comparable with M0/M1/M2-all on overall NDCG."
    s_all["role_note"] = "M2-all: comparable with M0/M1 (same population, same task)."
    run_all = save_run(s_all, p_all, {**CFG, "model": "M2-all", "selected": best_all, "name": "m2_all_val"})
    run_new = save_run(s_new, p_new, {**CFG, "model": "M2-new", "selected": best_new, "name": "m2_new_val"})
    cand_val_n = {
        str(n): bootstrap_ci(candidate_recall(cand_val[cand_val["rank"] <= n], ev_val.targets, vu), ["candidate_recall_new"], n_boot=nb, seed=seed)["candidate_recall_new"]
        for n in NS
    }

    recs_m0 = m0.recommend(vu, k)
    recs_m1 = PersonalModel(lam).recommend(h_val, vu, m0.ranking, k)
    _, p0 = evaluate(recs_m0, ev_val, n_boot=nb, seed=seed)
    _, p1 = evaluate(recs_m1, ev_val, n_boot=nb, seed=seed)
    cmp_metrics = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]
    full = [x for x in cmp_metrics if p_all[x].notna().all()]
    R["validation"] = {
        "population": f"all validation users ({len(vu)})",
        "M2_all": s_all,
        "M2_new": s_new,
        "M2_new_candidate_recall_new_by_N": cand_val_n,
        "M2_all_minus_M1": paired_difference(p_all, p1, full + [], n_boot=nb, seed=seed),
        "M2_all_minus_M0": paired_difference(p_all, p0, full, n_boot=nb, seed=seed),
        "M2_new_minus_M1_on_new_items": paired_difference(
            p_new[p_new["recall_new@10"].notna()], p1[p1["recall_new@10"].notna()], ["recall_new@10"], n_boot=nb, seed=seed
        ),
        "runs": {"M2_all": run_all.name, "M2_new": run_new.name},
    }

    # ---- explanations (local only)
    ex_u = vu[:1]
    ex = models[sn].recommend(h_val, ex_u, m0.ranking, k, weighting=wn, exclude_history=True, lam=lam, explain=True).head(5)
    ex["name"] = ex["product_id"].map(names)
    ex["reason"] = ex.apply(lambda r: explain_row(r, names), axis=1)
    R["explanation_examples_local_only"] = ex[["rank", "name", "source", "reason"]].to_dict("records")
    R["neighbor_examples_local_only"] = {}
    for pid in m0.ranking[:3]:
        nb_df = models[sn].neighbors(int(pid), top=5)
        R["neighbor_examples_local_only"][names[int(pid)]] = [(names[int(p)], round(float(v), 4)) for p, v in nb_df.itertuples(index=False)]

    # ---- leakage checks with real M2 code (selected configs)
    def pipe(sim, w, excl):
        def run(tb, us):
            fu = us[us["user_id"].isin(dev_train_users(us, pct))]
            hf = history_before_target(tb, fu, groups=("train",))
            mm = ItemCF(sim, CFG["min_support"], CFG["n_neighbors"]).fit(hf)
            pop = PopularityModel().fit(hf)
            v = pd.Index(us.loc[us["group"] == "val", "user_id"].sort_values())
            hv = history_before_target(tb, us, groups=("val",))
            return mm.recommend(hv, v, pop.ranking, k, weighting=w, exclude_history=excl, lam=lam).reset_index(drop=True)
        return run

    tl = time.perf_counter()
    fit_plus_val = fit_ids.union(pd.Index(users.loc[users["group"] == "val", "user_id"]))
    R["leakage_checks"] = {
        "1_temporal_val_history": check_temporal(h_val, users)["ok"],
        "2_perturbation_m2_all": check_invariant_to_targets(pipe(sa, wa, False), tables, users, len(products))["ok"],
        "2_perturbation_m2_new": check_invariant_to_targets(pipe(sn, wn, True), tables, users, len(products))["ok"],
        "3_independence_m2_all": check_split_independence(pipe(sa, wa, False), tables, users, fit_user_ids=fit_plus_val)["ok"],
        "3_independence_m2_new": check_split_independence(pipe(sn, wn, True), tables, users, fit_user_ids=fit_plus_val)["ok"],
    }
    R["leakage_seconds"] = round(time.perf_counter() - tl, 1)
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)

    # ---- figure: 6 combinations, two panels (different metrics -> separate axes)
    keys = list(R["combos"])
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, vals, title in (
        (axes[0], [R["combos"][c]["m2_all"]["ndcg@10"] for c in keys], "M2-all NDCG@10 (train 20%)"),
        (axes[1], [R["combos"][c]["m2_new_candidate_recall_new"]["100"] for c in keys], "M2-new new-item candidate recall@100 (train 20%)"),
    ):
        y = [v["mean"] for v in vals]
        err = [[v["mean"] - v["lo"] for v in vals], [v["hi"] - v["mean"] for v in vals]]
        ax.bar(range(len(keys)), y, color=C_BLUE, width=0.6, yerr=err, capsize=3, ecolor=INK2)
        ax.set_xticks(range(len(keys)), [c.replace("|", "\n") for c in keys], fontsize=8, color=MUTED)
        ax.set_facecolor(SURFACE)
        ax.set_title(title, loc="left", color=INK, fontsize=10)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(AXIS)
        ax.tick_params(axis="y", colors=MUTED, labelsize=8)
    fig.set_facecolor(SURFACE)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "m2_combinations.png", dpi=150)
    plt.close(fig)

    (OUT / "03_m2.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("selected", R["selected"])
    print("val M2-all ndcg@10", round(s_all["overall"]["ndcg@10"]["mean"], 4), "| M2-new cand@100", round(cand_val_n["100"]["mean"], 4))
    print("leakage", R["leakage_checks"], "| repro", all(R["reproducibility"].values()), "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

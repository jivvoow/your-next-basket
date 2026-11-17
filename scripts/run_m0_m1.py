"""Phase 3-3: M0 Popularity + M1 Personal (D-013).

1. Fit M0 on TRAIN 20% sample history.
2. Choose lambda for M1 on TRAIN 20% sample targets (validation not used).
3. Evaluate M0 and M1 (fixed lambda) on the full validation split, same harness.
4. Run leakage checks 1-3 with the real model code.

Usage: .venv/Scripts/python scripts/run_m0_m1.py
Outputs (local, D-004): reports/phase3/runs/<id>/, reports/phase3/02_m0_m1.json,
                        reports/phase3/figures/m1_lambda_curve.png
"""

from __future__ import annotations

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
from ynb.data.split import Tables, dev_train_users, history_before_target  # noqa: E402
from ynb.evaluation.bootstrap import paired_difference  # noqa: E402
from ynb.evaluation.data import load_eval_data, load_tables  # noqa: E402
from ynb.evaluation.runner import REPORTED, EvalData, evaluate, save_run  # noqa: E402
from ynb.evaluation.segments import HISTORY_LABELS  # noqa: E402
from ynb.models.explain import explain_row  # noqa: E402
from ynb.models.m0_popularity import PopularityModel  # noqa: E402
from ynb.models.m1_personal import PersonalModel  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/m0_m1_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"
C_BLUE, SURFACE, INK, INK2, MUTED, GRID, AXIS = "#2a78d6", "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"


def fit_m0(tables: Tables, users: pd.DataFrame, pct: int) -> PopularityModel:
    fit = dev_train_users(users, pct)
    return PopularityModel().fit(history_before_target(tables, users[users["user_id"].isin(fit)], groups=("train",)))


def m1_val_pipeline(lam: float, pct: int):
    """End-to-end M0 (fallback) + M1 for validation users — used by leakage checks."""

    def run(tables: Tables, users: pd.DataFrame) -> pd.DataFrame:
        m0 = fit_m0(tables, users, pct)
        val = pd.Index(users.loc[users["group"] == "val", "user_id"].sort_values())
        h = history_before_target(tables, users, groups=("val",))
        return PersonalModel(lam).recommend(h, val, m0.ranking, k=10).reset_index(drop=True)

    return run


def lambda_curve_figure(curve: dict, grid: list[float], path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    for ax, m, title in ((axes[0], "ndcg@10", "NDCG@10"), (axes[1], "recall@10", "Recall@10")):
        y = [curve[l][m]["mean"] for l in grid]
        err = [[curve[l][m]["mean"] - curve[l][m]["lo"] for l in grid], [curve[l][m]["hi"] - curve[l][m]["mean"] for l in grid]]
        ax.errorbar(grid, y, yerr=err, color=C_BLUE, linewidth=2, marker="o", markersize=6, capsize=3)
        ax.set_facecolor(SURFACE)
        ax.set_title(f"M1 {title} by lambda (train 20% sample)", loc="left", color=INK, fontsize=10)
        ax.set_xlabel("lambda (1.0 = plain purchase count)", color=INK2, fontsize=9)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(AXIS)
        ax.tick_params(colors=MUTED, labelsize=8)
    fig.set_facecolor(SURFACE)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    t0 = time.perf_counter()
    pct, k, nb, seed = CFG["fit_pct"], CFG["k"], CFG["n_boot"], CFG["seed"]
    grid = CFG["lambda_grid"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = frozenset(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    R: dict = {"config": CFG}

    # ---- 1. M0 fit on train 20% history
    m0 = fit_m0(tables, users, pct)
    fit_ids = dev_train_users(users, pct)
    R["m0"] = {"fit_users": int(len(fit_ids)), "products_ranked": int(len(m0.ranking))}

    # ---- 2. lambda search on TRAIN 20% targets (validation not touched)
    fit_users = users[users["user_id"].isin(fit_ids)]
    h_fit = history_before_target(tables, fit_users, groups=("train",))
    ev_fit = EvalData(
        fit_users[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True),
        targets[targets["user_id"].isin(fit_ids)],
        unknown, m0.ranking, len(products), "train_sample",
    )
    curve, pu_by_lam = {}, {}
    for lam in grid:
        recs = PersonalModel(lam).recommend(h_fit, ev_fit.user_index, m0.ranking, k)
        s, pu = evaluate(recs, ev_fit, n_boot=nb, seed=seed)
        curve[lam] = {m: s["overall"][m] for m in ("ndcg@10", "recall@10", "fallback_share@10")}
        pu_by_lam[lam] = pu
        print(f"lambda {lam}: ndcg@10 {curve[lam]['ndcg@10']['mean']:.4f}  recall@10 {curve[lam]['recall@10']['mean']:.4f}", flush=True)
    best = max(grid, key=lambda l: curve[l]["ndcg@10"]["mean"])
    vs_best = {
        str(l): paired_difference(pu_by_lam[best], pu_by_lam[l], ["ndcg@10", "recall@10"], n_boot=nb, seed=seed)
        for l in grid if l != best
    }
    R["lambda_search"] = {
        "population": f"train {pct}% sample ({len(fit_ids)} users) — validation not used",
        "curve": {str(l): v for l, v in curve.items()},
        "selected_lambda": best,
        "best_minus_other_paired": vs_best,
        "c4_note": f"selected on {pct}% train sample; re-check at 40/60/100% in C4",
    }
    del pu_by_lam
    lambda_curve_figure(curve, grid, OUT / "figures" / "m1_lambda_curve.png")

    # ---- 3. validation: M0 vs M1(best), same harness, same users
    ev_val = load_eval_data("val", fit_pct=pct, tables=tables)
    assert (ev_val.popularity_ranking == m0.ranking).all(), "fallback ranking must equal M0 ranking (same fit data)"
    h_val = history_before_target(tables, users, groups=("val",))
    recs_m0 = m0.recommend(ev_val.user_index, k)
    recs_m1 = PersonalModel(best).recommend(h_val, ev_val.user_index, m0.ranking, k)
    s0, p0 = evaluate(recs_m0, ev_val, n_boot=nb, seed=seed)
    s1, p1 = evaluate(recs_m1, ev_val, n_boot=nb, seed=seed)
    run0 = save_run(s0, p0, {**CFG, "model": "M0", "name": "m0_popularity_val"})
    run1 = save_run(s1, p1, {**CFG, "model": "M1", "lambda": best, "name": "m1_personal_val"})
    full_metrics = [m for m in REPORTED if p1[m].notna().all() and p0[m].notna().all()]
    diff = paired_difference(p1, p0, full_metrics, n_boot=nb, seed=seed)
    seg_diff = {}
    for col, labels in (("history_bin", HISTORY_LABELS), ("basket_bin", ["1-4", "5-7", "8-11", "12-16", "17+"])):
        seg_diff[col] = {}
        for lab in labels:
            ids = p1.index[p1[col] == lab]
            seg_diff[col][lab] = paired_difference(p1.loc[ids], p0.loc[ids], ["ndcg@10", "recall@10"], n_boot=nb, seed=seed)
    R["validation"] = {
        "population": f"all validation users ({len(ev_val.user_index)})",
        "M0": s0,
        "M1": s1,
        "M1_minus_M0_paired": diff,
        "M1_minus_M0_paired_by_segment": seg_diff,
        "runs": {"M0": run0.name, "M1": run1.name},
    }
    first = ev_val.user_index[0]
    ex = recs_m1[recs_m1["user_id"] == first].head(5).copy()
    ex["name"] = ex["product_id"].map(products.set_index("product_id")["product_name"])
    ex["reason"] = ex.apply(explain_row, axis=1)
    R["explanation_examples_local_only"] = ex[["rank", "name", "source", "reason"]].to_dict("records")

    # ---- 4. leakage checks with the real model code
    tl = time.perf_counter()
    pipeline = m1_val_pipeline(best, pct)
    R["leakage_checks"] = {
        "1_temporal_val_history": check_temporal(h_val, users),
        "1_temporal_fit_history": check_temporal(h_fit, users),
        "2_label_perturbation_m0_m1_pipeline": check_invariant_to_targets(pipeline, tables, users, n_products=len(products), seed=0),
        "3_split_independence_m0_m1_pipeline": check_split_independence(
            pipeline, tables, users,
            fit_user_ids=fit_ids.union(pd.Index(users.loc[users["group"] == "val", "user_id"])),
        ),
    }
    R["leakage_seconds"] = round(time.perf_counter() - tl, 1)
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    (OUT / "02_m0_m1.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print("selected lambda", best)
    for name, s in (("M0", s0), ("M1", s1)):
        o = s["overall"]
        print(name, {m: round(o[m]["mean"], 4) for m in ("ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10", "fallback_share@10")})
    print("M1-M0 ndcg@10", {kk: round(v, 4) for kk, v in diff["ndcg@10"].items() if kk != "n_users"})
    print("leakage", {kk: v["ok"] for kk, v in R["leakage_checks"].items()}, "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

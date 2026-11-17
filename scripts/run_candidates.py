"""Phase 3-5: candidate pool experiment for M3 (D-015). No model is trained.

Grid H x N selected on TRAIN 20% (validation not used for selection), cosine
addition measured, size-vs-quality separated, EDA baseline kept, then the
rule-selected configuration is evaluated once on validation.

Usage: .venv/Scripts/python scripts/run_candidates.py
Outputs (local, D-004): reports/phase3/04_candidates.json, figures/candidates_pool_vs_recall.png
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ynb.data.interim import load_interim  # noqa: E402
from ynb.data.split import dev_train_users, history_before_target  # noqa: E402
from ynb.evaluation.bootstrap import bootstrap_ci  # noqa: E402
from ynb.evaluation.data import load_tables  # noqa: E402
from ynb.evaluation.metrics import candidate_recall  # noqa: E402
from ynb.evaluation.segments import HISTORY_EDGES, HISTORY_LABELS  # noqa: E402
from ynb.models.m0_popularity import PopularityModel  # noqa: E402
from ynb.models.m2_itemcf import ItemCF  # noqa: E402
from ynb.recommend.candidates import history_candidates, pool_size_stats, popularity_new_candidates, union_pool  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/candidates_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"
C_BLUE, C_ORANGE, C_AQUA = "#2a78d6", "#eb6834", "#1baf7a"
SURFACE, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"


class Ctx:
    """Everything needed to build pools for one user population."""

    def __init__(self, users_idx, history, targets, cond, cos, pop_ranking, lam):
        self.users = pd.Index(users_idx).sort_values()
        self.targets = targets[targets["user_id"].isin(self.users)]
        self.hist_all = history_candidates(history, self.users, lam, None)
        max_n = CFG["size_matched_cond_max_n"]
        self.cond = cond.top_n(history, self.users, max_n, CFG["cond_variant"]["weighting"], exclude_history=True, lam=lam)
        self.cos = cos.top_n(history, self.users, max(CFG["cos_variant"]["added_n"]), CFG["cos_variant"]["weighting"], exclude_history=True, lam=lam)
        self.pop = popularity_new_candidates(history, self.users, pop_ranking, CFG["eda_baseline"]["pop_top"])
        top1 = set(pop_ranking[: max(1, int(round(len(pop_ranking) * 0.01)))])
        self.top1 = top1
        self.pop_pos = pd.Series(np.arange(1, len(pop_ranking) + 1) / len(pop_ranking), index=pop_ranking)

    def pool(self, h=None, n=100, cos_n=0, pop_n=0) -> pd.DataFrame:
        parts = {
            "hist": self.hist_all if h is None else self.hist_all[self.hist_all["m1_rank"] <= h],
            "cond": self.cond[self.cond["rank"] <= n],
        }
        if cos_n:
            parts["cos"] = self.cos[self.cos["rank"] <= cos_n]
        if pop_n:
            parts["pop"] = self.pop.groupby("user_id").head(pop_n)
        return union_pool(parts)

    def evaluate(self, pool: pd.DataFrame, nb: int, seed: int) -> dict:
        cr = candidate_recall(pool, self.targets, self.users)
        ci = bootstrap_ci(cr, ["candidate_recall", "candidate_recall_repeat", "candidate_recall_new"], n_boot=nb, seed=seed)
        new_c = pool[~pool["in_hist"]]
        return {
            "pool_size": pool_size_stats(pool, self.users),
            **ci,
            "non_history_candidates_share_top1pct_popular": round(float(new_c["product_id"].isin(self.top1).mean()), 4),
            "non_history_candidates_mean_popularity_percentile": round(float(new_c["product_id"].map(self.pop_pos).mean()), 4),
            "distinct_non_history_products": int(new_c["product_id"].nunique()),
        }


def new_hits(pool_part: pd.DataFrame, targets: pd.DataFrame) -> int:
    new_t = targets[targets["is_repeat"] == 0][["user_id", "product_id"]]
    return int(len(pool_part[["user_id", "product_id"]].merge(new_t, on=["user_id", "product_id"])))


def main() -> None:
    t0 = time.perf_counter()
    lam, nb, seed, budget = CFG["lambda"], CFG["n_boot"], CFG["seed"], CFG["budget_mean_pool"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    fit_ids = dev_train_users(users, CFG["fit_pct"])
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    cond = ItemCF(CFG["cond_variant"]["similarity"], CFG["min_support"], CFG["n_neighbors"]).fit(h_fit)
    cos = ItemCF(CFG["cos_variant"]["similarity"], CFG["min_support"], CFG["n_neighbors"]).fit(h_fit)
    R: dict = {"config": CFG, "population_selection": f"train {CFG['fit_pct']}% sample ({len(fit_ids)} users); validation not used"}

    t = time.perf_counter()
    tr = Ctx(fit_ids, h_fit, targets, cond, cos, m0.ranking, lam)
    R["seconds_build_train_sources"] = round(time.perf_counter() - t, 1)

    # ---- 1. grid H x N
    grid = {}
    for h in CFG["history_top_h"]:
        for n in CFG["cond_top_n"]:
            key = f"H={'all' if h is None else h}|N={n}"
            grid[key] = tr.evaluate(tr.pool(h, n), nb, seed)
            g = grid[key]
            print(f"{key:14s} pool mean {g['pool_size']['mean']:7.1f} p95 {g['pool_size']['p95']:6.0f} | recall {g['candidate_recall']['mean']:.4f} rep {g['candidate_recall_repeat']['mean']:.4f} new {g['candidate_recall_new']['mean']:.4f}", flush=True)
    R["grid"] = grid
    within = {k: v for k, v in grid.items() if v["pool_size"]["mean"] <= budget}
    best = max(within, key=lambda k: (within[k]["candidate_recall"]["mean"], -within[k]["pool_size"]["mean"]))
    R["selected_B"] = {"config": best, "within_budget": sorted(within), "over_budget": sorted(set(grid) - set(within))}
    bh = None if best.split("|")[0] == "H=all" else int(best.split("|")[0][2:])
    bn = int(best.split("|")[1][2:])

    # ---- 2. old repeat items: what top-H truncation drops
    rep = tr.targets[tr.targets["is_repeat"] == 1].merge(tr.hist_all, on=["user_id", "product_id"], how="left")
    assert rep["m1_rank"].notna().all(), "every repeat target must be in the full history pool"
    edges = CFG["old_repeat_buckets"]
    rep["age_bucket"] = pd.cut(rep["orders_since_last"], [e[0] - 1 for e in edges] + [edges[-1][1]], labels=[f"{a}-{b}" if a != b else str(a) for a, b in edges])
    nh = users.set_index("user_id")["n_prior_orders"].astype(int)
    rep["history_bin"] = pd.cut(rep["user_id"].map(nh), HISTORY_EDGES, labels=HISTORY_LABELS)
    old = {}
    for col in ("age_bucket", "history_bin"):
        old[col] = {}
        for lab, g in rep.groupby(col, observed=True):
            old[col][str(lab)] = {
                "repeat_target_items": int(len(g)),
                "kept_with_H50": round(float((g["m1_rank"] <= 50).mean()), 4),
                "kept_with_H100": round(float((g["m1_rank"] <= 100).mean()), 4),
                "kept_with_all": 1.0,
            }
    old["overall"] = {f"kept_with_H{h}": round(float((rep["m1_rank"] <= h).mean()), 4) for h in (50, 100)}
    old["note"] = "share of repeat target items (micro) that remain in the pool when history is cut to top-H by M1 score"
    R["old_repeat_analysis"] = old

    # ---- 3. cosine addition (C) vs conditional-only, size vs quality
    base_pool = tr.pool(bh, bn)
    base_eval = grid[best]
    cos_eval = {}
    for cn in CFG["cos_variant"]["added_n"]:
        p_c = tr.pool(bh, bn, cos_n=cn)
        added = p_c[p_c["in_cos"] & ~p_c["in_cond"] & ~p_c["in_hist"]]  # unique additions only
        e = tr.evaluate(p_c, nb, seed)
        # size-matched conditional-only pool
        # history and conditional candidates are disjoint by construction (cond excludes
        # bought items), so the mean pool size for cond top-m is computed without building pools
        target_mean = e["pool_size"]["mean"]
        hist_h = tr.hist_all if bh is None else tr.hist_all[tr.hist_all["m1_rank"] <= bh]
        hist_mean = hist_h.groupby("user_id").size().reindex(tr.users, fill_value=0).mean()
        avail = tr.cond.groupby("user_id").size().reindex(tr.users, fill_value=0).to_numpy()
        ms = np.arange(bn, CFG["size_matched_cond_max_n"] + 1, 5)
        means = np.array([hist_mean + np.minimum(avail, m).mean() for m in ms])
        best_m = int(ms[np.argmin(np.abs(means - target_mean))])
        m_pool = tr.pool(bh, best_m)
        best_eval = tr.evaluate(m_pool, nb, seed)
        cond_added = m_pool[m_pool["in_cond"] & ~m_pool["in_hist"]].merge(
            base_pool[["user_id", "product_id"]], on=["user_id", "product_id"], how="left", indicator=True
        )
        cond_added = cond_added[cond_added["_merge"] == "left_only"]
        cos_eval[f"cos_{cn}"] = {
            "pool": e,
            "unique_added_candidates_total": int(len(added)),
            "unique_added_per_user_mean": round(len(added) / len(tr.users), 2),
            "new_target_hits_from_added": new_hits(added, tr.targets),
            "new_hits_per_1000_added": round(1000 * new_hits(added, tr.targets) / max(1, len(added)), 2),
            "added_share_top1pct_popular": round(float(added["product_id"].isin(tr.top1).mean()), 4),
            "added_mean_popularity_percentile": round(float(added["product_id"].map(tr.pop_pos).mean()), 4),
            "size_matched_conditional_only": {
                "cond_top_n": best_m, "pool": best_eval,
                "added_candidates_total": int(len(cond_added)),
                "new_hits_per_1000_added": round(1000 * new_hits(cond_added, tr.targets) / max(1, len(cond_added)), 2),
            },
        }
        print(f"+cos{cn}: pool {e['pool_size']['mean']:.1f} new {e['candidate_recall_new']['mean']:.4f} | size-matched cond N={best_m}: pool {best_eval['pool_size']['mean']:.1f} new {best_eval['candidate_recall_new']['mean']:.4f}", flush=True)
    R["cosine_addition"] = {"base": best, "base_eval": base_eval, **cos_eval}

    # ---- 4. EDA baseline (history all + cosine 100 + popularity 100)
    R["eda_baseline"] = tr.evaluate(tr.pool(None, 0, cos_n=CFG["eda_baseline"]["cos_top"], pop_n=CFG["eda_baseline"]["pop_top"]), nb, seed)
    R["eda_baseline"]["note"] = "EDA composition rebuilt with train-20% statistics (EDA itself used full-train statistics)"

    # ---- 5. validation: rule-selected B configuration only
    t = time.perf_counter()
    val_ids = pd.Index(users.loc[users["group"] == "val", "user_id"])
    h_val = history_before_target(tables, users, groups=("val",))
    va = Ctx(val_ids, h_val, targets, cond, cos, m0.ranking, lam)
    R["validation_selected_B"] = {"config": best, **va.evaluate(va.pool(bh, bn), nb, seed),
                                  "population": f"all validation users ({len(val_ids)})"}
    R["seconds_validation"] = round(time.perf_counter() - t, 1)
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)

    # ---- figure
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    xs = [v["pool_size"]["mean"] for v in grid.values()]
    ys = [v["candidate_recall"]["mean"] * 100 for v in grid.values()]
    ax.scatter(xs, ys, s=40, color=C_BLUE, label="History top-H + conditional top-N (grid)", zorder=3)
    for (k, v), x, y in zip(grid.items(), xs, ys):
        ax.annotate(k.replace("|", " "), (x, y), xytext=(4, -10), textcoords="offset points", fontsize=7, color=INK2)
    for name, c in cos_eval.items():
        ax.scatter(c["pool"]["pool_size"]["mean"], c["pool"]["candidate_recall"]["mean"] * 100, s=48, color=C_ORANGE, marker="D", zorder=3)
        ax.annotate(f"{best.replace('|', ' ')} +{name}", (c["pool"]["pool_size"]["mean"], c["pool"]["candidate_recall"]["mean"] * 100), xytext=(4, 4), textcoords="offset points", fontsize=7, color=INK2)
    eb = R["eda_baseline"]
    ax.scatter(eb["pool_size"]["mean"], eb["candidate_recall"]["mean"] * 100, s=52, color=C_AQUA, marker="s", zorder=3, label="EDA baseline")
    ax.axvline(budget, color=MUTED, linestyle="--", linewidth=1)
    ax.annotate("budget", (budget, min(ys)), xytext=(3, 0), textcoords="offset points", fontsize=7, color=MUTED)
    ax.scatter([], [], s=48, color=C_ORANGE, marker="D", label="+ cosine candidates")
    ax.legend(frameon=False, fontsize=7, labelcolor=INK2, loc="lower right")
    ax.set_facecolor(SURFACE)
    fig.set_facecolor(SURFACE)
    ax.set_title("Candidate recall vs mean pool size (train 20% sample)", loc="left", color=INK, fontsize=10)
    ax.set_xlabel("Mean candidates per customer", color=INK2, fontsize=9)
    ax.set_ylabel("Target items in pool (%)", color=INK2, fontsize=9)
    ax.grid(color=GRID, linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=MUTED, labelsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "candidates_pool_vs_recall.png", dpi=150)
    plt.close(fig)

    (OUT / "04_candidates.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("selected B", best, "| val recall", round(R["validation_selected_B"]["candidate_recall"]["mean"], 4), "| runtime", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

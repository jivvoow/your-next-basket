"""D-018 slot experiment: role-separated lists (repeat slot + new slot).

S1 = M1 + M2-new, S2 = M3-B + M2-new, S3 = M3-A + M2-new, ratios 9/1, 8/2, 7/3.
Evaluated on inner validation AND external validation (same 9 fixed configs).
Standalone M1 / M3 / M2-new kept as baselines. Test untouched.

Usage: .venv/Scripts/python -u scripts/run_slots.py
Outputs (local, D-004): reports/phase3/06_slots.json, runs/, figures/slots_tradeoff.png
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import lightgbm as lgb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ynb.data.interim import load_interim  # noqa: E402
from ynb.data.rules import unknown_category_product_ids  # noqa: E402
from ynb.data.split import dev_train_users, history_before_target, stable_bucket  # noqa: E402
from ynb.evaluation.bootstrap import paired_difference  # noqa: E402
from ynb.evaluation.data import load_tables  # noqa: E402
from ynb.evaluation.runner import EvalData, evaluate, save_run  # noqa: E402
from ynb.features.m3_features import BASE_FEATURES, CONTEXT_FEATURES, build_features  # noqa: E402
from ynb.models.m0_popularity import PopularityModel  # noqa: E402
from ynb.models.m1_personal import PersonalModel, score_history  # noqa: E402
from ynb.models.m2_itemcf import ItemCF  # noqa: E402
from ynb.recommend.slots import compose_slots  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "configs/experiments/slots_v1.json").read_text(encoding="utf-8"))
M3CFG = json.loads((ROOT / "configs/experiments/m3_lgbm_v1.json").read_text(encoding="utf-8"))
OUT = ROOT / "reports" / "phase3"
CMP = ["ndcg@10", "recall@10", "recall_repeat@10", "recall_new@10"]
COLORS = {"S1": "#2a78d6", "S2": "#eb6834", "S3": "#1baf7a"}
SURFACE, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"


def diversity(recs: pd.DataFrame, products: pd.DataFrame) -> dict:
    p = products.set_index("product_id")
    r = recs.assign(aisle=recs["product_id"].map(p["aisle_id"]), dept=recs["product_id"].map(p["department_id"]))
    g = r.groupby("user_id")
    return {
        "mean_distinct_aisles_per_list": round(float(g["aisle"].nunique().mean()), 3),
        "mean_distinct_departments_per_list": round(float(g["dept"].nunique().mean()), 3),
    }


def main() -> None:
    t0 = time.perf_counter()
    k, nb, seed = CFG["k"], CFG["n_boot"], CFG["seed"]
    tables = load_tables()
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    products = load_interim("products")
    unknown = set(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    fit_ids = dev_train_users(users, M3CFG["fit_pct"])
    b = stable_bucket(fit_ids, M3CFG["inner_split"]["salt"], 100)
    pops = {
        "inner_val": pd.Index(fit_ids[b >= M3CFG["inner_split"]["train_pct"]]).sort_values(),
        "val": pd.Index(users.loc[users["group"] == "val", "user_id"]).sort_values(),
    }
    h_fit = history_before_target(tables, users[users["user_id"].isin(fit_ids)], groups=("train",))
    m0 = PopularityModel().fit(h_fit)
    cf = ItemCF("conditional", 30, 100).fit(h_fit)
    boosters = {v: lgb.Booster(model_file=str(ROOT / "artifacts" / "m3" / f"m3_{v}.txt")) for v in ("A", "B")}
    cols = {"A": BASE_FEATURES, "B": BASE_FEATURES + CONTEXT_FEATURES}
    R: dict = {"config": CFG, "populations": {n: int(len(ids)) for n, ids in pops.items()}, "results": {}}

    for pname, ids in pops.items():
        print(f"== {pname} ({len(ids)} users)", flush=True)
        uu = users[users["user_id"].isin(ids)]
        hist = history_before_target(tables, uu, groups=tuple(sorted(set(uu["group"].astype(str)))))
        bought = hist.groupby("user_id")["product_id"].agg(set).to_dict()
        feats = build_features(tables, users, ids, fit_ids, cf, products, unknown, with_context=True)
        ev = EvalData(uu[["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True),
                      targets[targets["user_id"].isin(ids)], frozenset(unknown), m0.ranking, len(products), pname)

        m3_scores = {v: feats[["user_id", "product_id", "src_personal"]].assign(score=boosters[v].predict(feats[cols[v]])) for v in ("A", "B")}
        repeat_rank = {
            "S1": score_history(hist, 0.8)[["user_id", "product_id", "score"]],
            "S2": m3_scores["B"].loc[m3_scores["B"]["src_personal"] > 0, ["user_id", "product_id", "score"]],
            "S3": m3_scores["A"].loc[m3_scores["A"]["src_personal"] > 0, ["user_id", "product_id", "score"]],
        }
        new_rank = cf.top_n(hist, ids, k, "recency", exclude_history=True, lam=0.8)[["user_id", "product_id", "score"]]

        lists = {
            "M1": PersonalModel(0.8).recommend(hist, ids, m0.ranking, k),
            "M2_new": cf.recommend(hist, ids, m0.ranking, k, weighting="recency", exclude_history=True),
        }
        for v in ("A", "B"):
            s = m3_scores[v].sort_values(["user_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort").groupby("user_id").head(k)
            s = s.assign(source=np.where(s["src_personal"] > 0, "personal", "item_cf"))
            from ynb.recommend.fallback import fill_with_fallback
            lists[f"M3_{v}"] = fill_with_fallback(s[["user_id", "product_id", "score", "source"]], ids, m0.ranking, k)
        for sname, rr in repeat_rank.items():
            for nr, nn in CFG["repeat_new_ratios"]:
                lists[f"{sname}_{nr}+{nn}"] = compose_slots(rr, new_rank, ids, nr, k, m0.ranking, bought)

        res, pu = {}, {}
        for name, recs in lists.items():
            dup = int(recs.duplicated(["user_id", "product_id"]).sum())
            s, p = evaluate(recs, ev, n_boot=nb, seed=seed)  # evaluate() also refuses duplicates
            res[name] = {"overall": {m: s["overall"][m] for m in CMP + ["precision@10", "hit@10", "fallback_share@10"]},
                         "composition_share_of_rows": s["sources"]["share_of_top_k_rows"],
                         "beyond_accuracy": s["beyond_accuracy"], "diversity": diversity(recs, products),
                         "duplicates": dup,
                         "history_bin_ndcg@10": {l: v["ndcg@10"]["mean"] for l, v in s["segments"]["history_bin"].items()}}
            pu[name] = p
            if pname == "val" and "+" in name:
                save_run(s, p, {**CFG, "list": name, "name": f"slots_{name}_val"})
            print(f"  {name:10s} ndcg {s['overall']['ndcg@10']['mean']:.4f} rec {s['overall']['recall@10']['mean']:.4f} "
                  f"rep {s['overall']['recall_repeat@10']['mean']:.4f} new {s['overall']['recall_new@10']['mean']:.4f}", flush=True)
        paired = {}
        base_of = {"S1": "M1", "S2": "M3_B", "S3": "M3_A"}
        for sname in ("S1", "S2", "S3"):
            for nr, nn in CFG["repeat_new_ratios"]:
                key = f"{sname}_{nr}+{nn}"
                paired[f"{key} - {base_of[sname]}"] = paired_difference(pu[key], pu[base_of[sname]], CMP, n_boot=nb, seed=seed)
                if sname != "S1":
                    paired[f"{key} - S1_{nr}+{nn}"] = paired_difference(pu[key], pu[f"S1_{nr}+{nn}"], CMP, n_boot=nb, seed=seed)
        for nr, nn in CFG["repeat_new_ratios"]:
            if (nr, nn) != (8, 2):
                paired[f"S2_{nr}+{nn} - S2_8+2"] = paired_difference(pu[f"S2_{nr}+{nn}"], pu["S2_8+2"], CMP, n_boot=nb, seed=seed)
        R["results"][pname] = {"lists": res, "paired": paired}

    # figure: repeat recall vs new recall on validation
    v = R["results"]["val"]["lists"]
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for sname in ("S1", "S2", "S3"):
        xs = [v[f"{sname}_{a}+{b}"]["overall"]["recall_new@10"]["mean"] * 100 for a, b in CFG["repeat_new_ratios"]]
        ys = [v[f"{sname}_{a}+{b}"]["overall"]["recall_repeat@10"]["mean"] * 100 for a, b in CFG["repeat_new_ratios"]]
        ax.plot(xs, ys, color=COLORS[sname], linewidth=2, marker="o", markersize=6, label={"S1": "S1 M1 + M2-new", "S2": "S2 M3-B + M2-new", "S3": "S3 M3-A + M2-new"}[sname])
        for (a, b2), x, y in zip(CFG["repeat_new_ratios"], xs, ys):
            ax.annotate(f"{a}+{b2}", (x, y), xytext=(4, 3), textcoords="offset points", fontsize=7, color=INK2)
    for name in ("M1", "M3_B"):
        ax.scatter(v[name]["overall"]["recall_new@10"]["mean"] * 100, v[name]["overall"]["recall_repeat@10"]["mean"] * 100, color=MUTED, marker="s", s=36, zorder=3)
        ax.annotate(f"{name} alone", (v[name]["overall"]["recall_new@10"]["mean"] * 100, v[name]["overall"]["recall_repeat@10"]["mean"] * 100), xytext=(4, -10), textcoords="offset points", fontsize=7, color=MUTED)
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2)
    ax.set_facecolor(SURFACE)
    fig.set_facecolor(SURFACE)
    ax.set_title("Repeat vs new-item recall@10 by slot ratio (validation)", loc="left", color=INK, fontsize=10)
    ax.set_xlabel("New-item recall@10 (%)", color=INK2, fontsize=9)
    ax.set_ylabel("Repeat-item recall@10 (%)", color=INK2, fontsize=9)
    ax.grid(color=GRID, linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=MUTED, labelsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "figures" / "slots_tradeoff.png", dpi=150)
    plt.close(fig)

    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    (OUT / "06_slots.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print("done", R["runtime_seconds"], "s")


if __name__ == "__main__":
    main()

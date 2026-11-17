"""Phase 2-5: design-oriented EDA on TRAIN-group users only.

Usage:
    .venv/Scripts/python scripts/eda.py

Outputs (git-ignored, D-004):
    reports/phase2/05_eda.json, reports/phase2/05_eda.md
    reports/phase2/figures/*.png
No model is trained. Coverage numbers are candidate-pool ceilings, not performance.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ynb.data.interim import load_interim  # noqa: E402
from ynb.data.rules import unknown_category_product_ids  # noqa: E402
from ynb.data.split import Tables, dev_train_users, history_before_target  # noqa: E402
from ynb.eda import (  # noqa: E402
    basket_matrix,
    concentration_shares,
    cooccurrence,
    cosine_from_cooccurrence,
    coverage,
    repeat_buyer_rate,
    top_n_excluding,
)

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "phase2"
FIG = REPORT / "figures"
MIN_SUPPORT = 30  # products with >= this many train-history purchases enter the co-purchase matrix
HIST_BINS = [2, 5, 10, 20, 40, 99]  # n_prior_orders bins: 3-5, 6-10, 11-20, 21-40, 41-99
HIST_LABELS = ["3-5", "6-10", "11-20", "21-40", "41-99"]
NS = [20, 50, 100, 200]

# reference palette (dataviz skill, light mode): categorical slots in fixed order
C_BLUE, C_ORANGE = "#2a78d6", "#eb6834"
SURFACE, INK, INK2, MUTED, GRID, AXIS = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7"


def style(ax, title, xlabel, ylabel):
    ax.set_facecolor(SURFACE)
    ax.figure.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.set_xlabel(xlabel, color=INK2, fontsize=9)
    ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=MUTED, labelsize=8)


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=150)
    plt.close(fig)


def q(s: pd.Series, qs=(0.1, 0.25, 0.5, 0.75, 0.9, 0.99)) -> dict:
    return {f"p{int(x * 100)}": round(float(v), 3) for x, v in s.quantile(list(qs)).items()}


def main() -> None:
    t0 = time.perf_counter()
    R: dict = {"scope": {}}
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    orders = load_interim("orders")
    tables = Tables(
        orders[["order_id", "user_id", "eval_set", "order_number"]],
        load_interim("order_products__prior", columns=["order_id", "product_id", "add_to_cart_order"]),
        load_interim("order_products__train", columns=["order_id", "product_id", "add_to_cart_order"]),
    )
    products = load_interim("products")
    aisles, depts = load_interim("aisles"), load_interim("departments")
    unknown_ids = set(unknown_category_product_ids(products, aisles, depts))

    tr_users = users[users["group"] == "train"].copy()
    tr_users["hist_bin"] = pd.cut(tr_users["n_prior_orders"].astype(int), HIST_BINS, labels=HIST_LABELS)
    hist = history_before_target(tables, users, groups=("train",))
    tgt = targets[targets["user_id"].isin(tr_users["user_id"])].copy()
    R["scope"] = {
        "population": "train group only (validation/test not inspected)",
        "users": int(len(tr_users)),
        "history_orders": int(hist["order_id"].nunique()),
        "history_rows": int(len(hist)),
        "target_rows": int(len(tgt)),
    }
    print("loaded", R["scope"], flush=True)

    # ------------------------------------------------------------ A. product purchase / repeat patterns
    counts = hist["product_id"].value_counts()
    rbr = repeat_buyer_rate(hist)
    rbr["pop_decile"] = pd.qcut(rbr["buyers"].rank(method="first"), 10, labels=range(1, 11))
    dec = rbr.groupby("pop_decile", observed=True).apply(
        lambda d: pd.Series({"products": len(d), "median_buyers": d["buyers"].median(),
                             "buyer_weighted_repeat_rate": np.average(d["repeat_buyer_rate"], weights=d["buyers"])})
    )
    R["A_products"] = {
        "products_purchased": int(len(counts)),
        **concentration_shares(counts),
        "products_under_10_purchases": int((counts < 10).sum()),
        "purchase_share_of_products_under_10": round(float(counts[counts < 10].sum() / counts.sum()), 4),
        "spearman_buyers_vs_repeat_buyer_rate": round(float(rbr["buyers"].corr(rbr["repeat_buyer_rate"], method="spearman")), 3),
        "repeat_buyer_rate_by_popularity_decile": {int(k): {kk: round(float(vv), 3) for kk, vv in v.items()} for k, v in dec.iterrows()},
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    c = counts.to_numpy()
    ax.plot(np.arange(1, len(c) + 1) / len(c) * 100, np.cumsum(c) / c.sum() * 100, color=C_BLUE, linewidth=2)
    style(ax, "Cumulative share of purchases by product rank (train history)", "Top products (%)", "Share of purchases (%)")
    save(fig, "A1_purchase_concentration.png")
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.bar(dec.index.astype(int), dec["buyer_weighted_repeat_rate"] * 100, color=C_BLUE, width=0.7)
    style(ax, "Share of buyers who bought a product again, by popularity decile", "Popularity decile (1 = least bought)", "Repeat buyers (%)")
    save(fig, "A2_repeat_buyer_rate_by_popularity.png")
    print("A done", flush=True)

    # ------------------------------------------------------------ B. order counts and cycles
    o_tr = orders[orders["user_id"].isin(tr_users["user_id"]) & (orders["eval_set"] == "prior")]
    iv = o_tr.dropna(subset=["days_since_prior_order"])
    per_user_iv = iv.groupby("user_id")["days_since_prior_order"].agg(["median", "mean"])
    per_user_cap = iv.groupby("user_id")["days_since_prior_order"].apply(lambda s: float((s == 30).mean()))
    tmp = tr_users.set_index("user_id").join(per_user_iv)
    R["B_customers"] = {
        "n_prior_orders": q(tr_users["n_prior_orders"].astype(int)),
        "users_by_history_bin": tr_users["hist_bin"].value_counts().reindex(HIST_LABELS).astype(int).to_dict(),
        "interval_all_orders_mean": round(float(iv["days_since_prior_order"].mean()), 2),
        "interval_all_orders_median": round(float(iv["days_since_prior_order"].median()), 2),
        "per_user_median_interval": q(per_user_iv["median"]),
        "per_user_capped_share": q(per_user_cap),
        "spearman_n_orders_vs_median_interval": round(float(tmp["n_prior_orders"].astype(float).corr(tmp["median"], method="spearman")), 3),
        "note": "30 = cap ('30 days or more'); means are biased low (D-010)",
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    vc = tr_users["n_prior_orders"].astype(int).value_counts().sort_index()
    ax.bar(vc.index, vc.values, color=C_BLUE, width=0.8)
    style(ax, "Customers by number of past orders (train group)", "Past orders", "Customers")
    save(fig, "B1_history_length.png")
    print("B done", flush=True)

    # ------------------------------------------------------------ C. co-purchase structure
    t = time.perf_counter()
    P = pd.Index(counts[counts >= MIN_SUPPORT].index.sort_values(), name="product_id")
    x, _ = basket_matrix(hist[["order_id", "product_id"]], P)
    C = cooccurrence(x)
    n_orders = x.shape[0]
    C_off = C.copy()
    C_off.setdiag(0)
    C_off.eliminate_zeros()
    nb5 = np.diff((C_off >= 5).astype(np.int8).tocsr().indptr)
    diag = C.diagonal()
    coo = sp_upper_pairs(C_off, min_co=200)
    coo["lift"] = coo["co"] * n_orders / (diag[coo["i"]] * diag[coo["j"]])
    names = products.set_index("product_id")["product_name"]
    top_lift = coo.sort_values("lift", ascending=False).head(10)
    R["C_copurchase"] = {
        "min_support": MIN_SUPPORT,
        "products_in_matrix": int(len(P)),
        "purchase_share_covered_by_matrix_products": round(float(counts[P].sum() / counts.sum()), 4),
        "basket_orders": int(n_orders),
        "nonzero_pairs": int(C_off.nnz // 2),
        "neighbors_with_co_ge5_per_product": q(pd.Series(nb5)),
        "products_with_0_neighbors_co_ge5": int((nb5 == 0).sum()),
        "top_lift_pairs_co_ge200": [
            {"a": names[P[i]], "b": names[P[j]], "co": int(co), "lift": round(float(l), 1)}
            for i, j, co, l in top_lift[["i", "j", "co", "lift"]].itertuples(index=False)
        ],
        "seconds": round(time.perf_counter() - t, 1),
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    edges = [0, 1, 10, 50, 200, 1000, np.inf]
    labels = ["0", "1-9", "10-49", "50-199", "200-999", "1000+"]
    b = pd.cut(pd.Series(nb5), edges, right=False, labels=labels).value_counts().reindex(labels)
    ax.bar(labels, b.values, color=C_BLUE, width=0.7)
    style(ax, f"Products by number of partners bought together >= 5 times\n(products with >= {MIN_SUPPORT} purchases)", "Co-purchase partners", "Products")
    save(fig, "C1_copurchase_partners.png")
    print("C done", R["C_copurchase"]["seconds"], "s", flush=True)

    # ------------------------------------------------------------ D. repeat vs new in target baskets
    per_user = tgt.groupby("user_id")["is_repeat"].agg(["mean", "size"])
    tu = tr_users.set_index("user_id").join(per_user)
    hist_distinct = hist.groupby("user_id")["product_id"].nunique()
    tu["hist_distinct"] = hist_distinct
    by_bin = tu.groupby("hist_bin", observed=True).agg(
        users=("mean", "size"), mean_target_size=("size", "mean"), mean_repeat_share=("mean", "mean"),
        mean_distinct_history_items=("hist_distinct", "mean"),
    )
    micro_by_bin = tgt.merge(tr_users[["user_id", "hist_bin"]], on="user_id").groupby("hist_bin", observed=True)["is_repeat"].mean()
    by_bin["micro_repeat_share"] = micro_by_bin

    # repeat item properties: frequency rank inside the user's history, recency
    uf = hist.groupby(["user_id", "product_id"]).agg(freq=("order_id", "size"), last=("order_number", "max")).reset_index()
    uf = uf.sort_values(["user_id", "freq", "last", "product_id"], ascending=[True, False, False, True])
    uf["freq_rank"] = uf.groupby("user_id").cumcount() + 1
    rep = tgt[tgt["is_repeat"] == 1].merge(uf, on=["user_id", "product_id"], how="left")
    rep = rep.merge(tr_users[["user_id", "target_order_number"]], on="user_id")
    rep["orders_since_last"] = rep["target_order_number"] - rep["last"]
    rebought = tgt[tgt["is_repeat"] == 1].groupby("user_id").size()
    tu["share_of_history_items_rebought"] = (rebought / tu["hist_distinct"]).fillna(0)

    pop_rank = pd.Series(np.arange(1, len(counts) + 1), index=counts.index)
    new = tgt[tgt["is_repeat"] == 0].copy()
    new["pop_rank"] = new["product_id"].map(pop_rank)
    R["D_repeat_new"] = {
        "target_rows_repeat_share": round(float(tgt["is_repeat"].mean()), 4),
        "per_user_repeat_share": q(tu["mean"].dropna()),
        "users_all_repeat": int((tu["mean"] == 1).sum()),
        "users_all_new": int((tu["mean"] == 0).sum()),
        "by_history_bin": {str(k): {kk: round(float(vv), 3) for kk, vv in v.items()} for k, v in by_bin.iterrows()},
        "repeat_items_within_user_top_k_frequent": {
            f"top_{k}": round(float((rep["freq_rank"] <= k).mean()), 4) for k in (5, 10, 20, 50)
        },
        "repeat_items_orders_since_last_purchase": q(rep["orders_since_last"].astype(float)),
        "repeat_items_bought_in_previous_order": round(float((rep["orders_since_last"] == 1).mean()), 4),
        "share_of_history_items_rebought_per_user": q(tu["share_of_history_items_rebought"]),
        "new_items_global_popularity": {
            **{f"within_top_{n}": round(float((new["pop_rank"] <= n).mean()), 4) for n in (100, 1000, 5000)},
            "never_in_train_history": round(float(new["pop_rank"].isna().mean()), 4),
            "below_min_support": round(float((~new["product_id"].isin(P)).mean()), 4),
        },
        "note": "descriptive statistics on TRAIN users; not model performance",
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    ax.plot(HIST_LABELS, by_bin["micro_repeat_share"].reindex(HIST_LABELS) * 100, color=C_BLUE, linewidth=2, marker="o", markersize=6)
    style(ax, "Share of target-basket items the customer had bought before", "Past orders", "Repeat items (%)")
    ax.set_ylim(0, 100)
    save(fig, "D1_repeat_share_by_history.png")
    print("D done", flush=True)

    # ------------------------------------------------------------ E. basket size / composition
    tsize = tgt.groupby("user_id").size()
    past_size = hist.groupby(["user_id", "order_id"]).size().groupby("user_id").mean()
    dept = products.set_index("product_id")["department_id"]
    sample_orders = hist["order_id"].drop_duplicates().sample(200_000, random_state=0)
    hs = hist[hist["order_id"].isin(sample_orders)]
    depts_per_order = hs.assign(d=hs["product_id"].map(dept)).groupby("order_id")["d"].nunique()
    R["E_baskets"] = {
        "target_size": q(tsize.astype(float)),
        "target_size_quintile_edges": [float(v) for v in tsize.quantile([0.2, 0.4, 0.6, 0.8]).to_numpy()],
        "spearman_past_mean_size_vs_target_size": round(float(past_size.reindex(tsize.index).corr(tsize, method="spearman")), 3),
        "departments_per_history_order_sample200k": q(depts_per_order.astype(float)),
        "target_size_le_5_share": round(float((tsize <= 5).mean()), 4),
        "target_size_lt_10_share": round(float((tsize < 10).mean()), 4),
    }
    fig, ax = plt.subplots(figsize=(6, 3.4))
    vc = tsize.clip(upper=50).value_counts().sort_index()
    ax.bar(vc.index, vc.values, color=C_BLUE, width=0.8)
    style(ax, "Target basket size (train group; 50 = 50 or more)", "Items in target basket", "Customers")
    save(fig, "E1_target_basket_size.png")
    print("E done", flush=True)

    # ------------------------------------------------------------ F. Unknown-category products
    hist["unknown"] = hist["product_id"].isin(unknown_ids)
    tgt["unknown"] = tgt["product_id"].isin(unknown_ids)
    hist_pos = hist.merge(tr_users[["user_id", "n_prior_orders"]], on="user_id")
    hist_pos["rel_pos"] = hist_pos["order_number"] / hist_pos["n_prior_orders"].astype(float)
    rbr["unknown"] = rbr.index.isin(list(unknown_ids))
    norm = products["product_name"].str.strip().str.lower().str.replace(r"\s+", " ", regex=True)
    known_names = set(norm[~products["product_id"].isin(unknown_ids)])
    unknown_with_twin = int(norm[products["product_id"].isin(unknown_ids)].isin(known_names).sum())
    R["F_unknown"] = {
        "unknown_products": len(unknown_ids),
        "history_purchase_share": round(float(hist["unknown"].mean()), 4),
        "target_row_share": round(float(tgt["unknown"].mean()), 4),
        "target_share_among_new_items": round(float(tgt.loc[tgt["is_repeat"] == 0, "unknown"].mean()), 4),
        "target_share_among_repeat_items": round(float(tgt.loc[tgt["is_repeat"] == 1, "unknown"].mean()), 4),
        "buyer_weighted_repeat_rate_unknown": round(float(np.average(rbr.loc[rbr["unknown"], "repeat_buyer_rate"], weights=rbr.loc[rbr["unknown"], "buyers"])), 3),
        "buyer_weighted_repeat_rate_known": round(float(np.average(rbr.loc[~rbr["unknown"], "repeat_buyer_rate"], weights=rbr.loc[~rbr["unknown"], "buyers"])), 3),
        "mean_relative_history_position_unknown": round(float(hist_pos.loc[hist_pos["unknown"], "rel_pos"].mean()), 3),
        "mean_relative_history_position_known": round(float(hist_pos.loc[~hist_pos["unknown"], "rel_pos"].mean()), 3),
        "unknown_products_with_known_same_name": unknown_with_twin,
        "unknown_products_in_copurchase_matrix": int(P.isin(list(unknown_ids)).sum()),
    }
    del hist_pos
    print("F done", flush=True)

    # ------------------------------------------------------------ G. recommendability by history length (candidate-pool coverage)
    t = time.perf_counter()
    dev = dev_train_users(users, 20)
    hd = hist[hist["user_id"].isin(dev)]
    hist_sets = hd.groupby("user_id")["product_id"].agg(set).to_dict()
    td = tgt[tgt["user_id"].isin(dev)]
    new_t = td[td["is_repeat"] == 0].groupby("user_id")["product_id"].agg(set).reindex(dev).apply(lambda v: v if isinstance(v, set) else set()).to_dict()
    all_t = td.groupby("user_id")["product_id"].agg(set).to_dict()

    ranked = counts.index.to_numpy()
    pop_cands = {n: {} for n in NS}
    for u in dev:
        h = hist_sets.get(u, set())
        picked = [p for p in ranked[: max(NS) + len(h)] if p not in h][: max(NS)]
        for n in NS:
            pop_cands[n][u] = set(picked[:n])

    S = cosine_from_cooccurrence(C)
    del C, C_off
    col = P.get_indexer(hd["product_id"])
    keep = col >= 0
    ucodes = pd.Index(dev).get_indexer(hd["user_id"][keep])
    import scipy.sparse as sp

    H = sp.csr_matrix((np.ones(int(keep.sum()), dtype=np.float32), (ucodes, col[keep])), shape=(len(dev), len(P)))
    H.data[:] = 1.0
    cf_cands = {n: {} for n in NS}
    for start in range(0, len(dev), 1000):
        hc = H[start : start + 1000]
        scores = (hc @ S).toarray()
        top = top_n_excluding(scores, hc.toarray() > 0, max(NS))
        for r, u in enumerate(dev[start : start + 1000]):
            ids = [int(P[i]) for i in top[r] if i >= 0]
            for n in NS:
                cf_cands[n][u] = set(ids[:n])

    cov = {"dev_sample_users": int(len(dev))}
    cov["history_pool_covers_all_target_items"] = coverage(hist_sets, all_t)
    for n in NS:
        cov[f"new_items_popularity_top{n}"] = coverage(pop_cands[n], new_t)
        cov[f"new_items_cooccurrence_top{n}"] = coverage(cf_cands[n], new_t)
    union = {u: pop_cands[100][u] | cf_cands[100][u] for u in dev}
    cov["new_items_union_pop100_cooc100"] = coverage(union, new_t)
    full_pool = {u: hist_sets.get(u, set()) | union[u] for u in dev}
    cov["all_items_history_plus_union"] = coverage(full_pool, all_t)
    binmap = tr_users.set_index("user_id")["hist_bin"]
    cov_by_bin = {}
    for lab in HIST_LABELS:
        us = [u for u in dev if binmap.get(u) == lab]
        cov_by_bin[lab] = {
            "users": len(us),
            "history_pool_all_items": coverage({u: hist_sets.get(u, set()) for u in us}, {u: all_t.get(u, set()) for u in us})["micro_coverage"],
            "new_pop100": coverage({u: pop_cands[100][u] for u in us}, {u: new_t[u] for u in us})["micro_coverage"],
            "new_cooc100": coverage({u: cf_cands[100][u] for u in us}, {u: new_t[u] for u in us})["micro_coverage"],
        }
    cov["by_history_bin_n100"] = cov_by_bin
    cov["seconds"] = round(time.perf_counter() - t, 1)
    cov["note"] = "candidate-pool coverage (ceiling) on 20% dev sample of train users; NOT recommendation performance"
    R["G_coverage"] = cov

    fig, ax = plt.subplots(figsize=(6, 3.4))
    yp = [cov[f"new_items_popularity_top{n}"]["micro_coverage"] * 100 for n in NS]
    yc = [cov[f"new_items_cooccurrence_top{n}"]["micro_coverage"] * 100 for n in NS]
    ax.plot(NS, yc, color=C_BLUE, linewidth=2, marker="o", markersize=6, label="Co-purchase (cosine) pool")
    ax.plot(NS, yp, color=C_ORANGE, linewidth=2, marker="o", markersize=6, label="Popularity pool")
    ax.annotate("Co-purchase", (NS[-1], yc[-1]), xytext=(4, 0), textcoords="offset points", color=INK2, fontsize=8, va="center")
    ax.annotate("Popularity", (NS[-1], yp[-1]), xytext=(4, 0), textcoords="offset points", color=INK2, fontsize=8, va="center")
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2, loc="upper left")
    style(ax, "New target items contained in a candidate pool of size N\n(ceiling, not performance; 20% dev sample)", "Pool size N (excluding items already bought)", "New items covered (%)")
    ax.set_xticks(NS)
    ax.set_xlim(10, 235)
    save(fig, "G1_new_item_pool_coverage.png")
    print("G done", cov["seconds"], "s", flush=True)

    R["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    R["runtime_seconds"] = round(time.perf_counter() - t0, 1)
    REPORT.mkdir(parents=True, exist_ok=True)
    (REPORT / "05_eda.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (REPORT / "05_eda.md").write_text(
        "# 05 EDA (Phase 2-5) — raw results\n\n- **로컬 전용 (D-004)** · train group only · figures in `figures/`\n\n```json\n"
        + json.dumps(R, indent=2, ensure_ascii=False, default=str) + "\n```\n",
        encoding="utf-8",
    )
    print("done", R["runtime_seconds"], "s")


def sp_upper_pairs(c, min_co: int) -> pd.DataFrame:
    coo = c.tocoo()
    m = (coo.row < coo.col) & (coo.data >= min_co)
    return pd.DataFrame({"i": coo.row[m], "j": coo.col[m], "co": coo.data[m]})


if __name__ == "__main__":
    main()

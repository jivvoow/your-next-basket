"""Generate DUMMY serving artifacts with the same SHAPES as the final M3-B serving set — random values only.

No Instacart data is read. Shapes (counts only) come from the local file reports/phase3/13_serving_shapes_final.json
and are hard-coded below so this script runs without any data:
  products 49,688 · conditional item-CF 25,027 x 25,027 with 100 neighbours/row · product x dow rows 286,597 ·
  product x hour-bucket rows 225,424 · LightGBM LambdaRank 94 trees x 31 leaves on the 26 frozen features.
Request users are synthetic (median ~9 past orders, ~80 history lines).

Usage: .venv/Scripts/python tools/make_dummy.py OUT_DIR
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import scipy.sparse as sp

N_PRODUCTS = 49_688
CF_PRODUCTS, CF_NEIGHBORS = 25_027, 100
DOW_ROWS, HOUR_ROWS = 286_597, 225_424
N_TREES, LEAVES = 94, 31
N_USERS = 300
FEATURES = ["up_m1_score", "up_freq", "up_orders_since_last", "up_freq_ratio", "up_in_history", "p_popularity", "p_repeat_buyer_rate", "p_aisle_id", "p_department_id", "p_is_unknown", "u_n_orders", "u_mean_basket", "u_median_interval", "u_capped_share", "src_personal", "src_item_cf", "cf_score", "cf_rank",
            "ctx_u_mode_dow", "ctx_u_mode_dow_share", "ctx_u_mode_hour_bucket", "ctx_p_share_at_user_dow", "ctx_p_share_at_user_hour", "ctx_up_days_since_last", "ctx_up_mean_gap_days", "ctx_up_gap_ratio"]


def main(out: Path) -> None:
    rng = np.random.default_rng(0)
    out.mkdir(parents=True, exist_ok=True)
    pids = np.arange(1, N_PRODUCTS + 1, dtype=np.int64)
    weight = 1.0 / np.arange(1, N_PRODUCTS + 1) ** 1.05  # power-law popularity over a random order
    rng.shuffle(weight)
    weight /= weight.sum()
    ranking = pids[np.argsort(-weight, kind="stable")]
    np.savez_compressed(out / "popularity.npz", top2000=ranking[:2000])

    # conditional item-CF (row i -> top-100 neighbours), random similarities
    cf_pids = np.sort(rng.choice(pids, CF_PRODUCTS, replace=False, p=weight))
    rows = np.repeat(np.arange(CF_PRODUCTS), CF_NEIGHBORS)
    cols = np.concatenate([rng.choice(CF_PRODUCTS, CF_NEIGHBORS, replace=False) for _ in range(CF_PRODUCTS)])
    vals = rng.random(len(rows), dtype=np.float32)
    S = sp.csr_matrix((vals, (rows, cols)), shape=(CF_PRODUCTS, CF_PRODUCTS))
    sp.save_npz(out / "cf_conditional.npz", S)
    np.savez_compressed(out / "cf_products.npz", product_id=cf_pids)

    # product statistics (same columns / dtypes as product_stats)
    np.savez_compressed(out / "product_stats.npz", product_id=pids,
                        p_aisle_id=rng.integers(1, 135, N_PRODUCTS).astype(np.uint8), p_department_id=rng.integers(1, 22, N_PRODUCTS).astype(np.uint8),
                        p_popularity=(weight * 3e6).astype(np.float64), p_repeat_buyer_rate=rng.random(N_PRODUCTS), p_is_unknown=(rng.random(N_PRODUCTS) < 0.02).astype(np.uint8))
    # unique (product, dow) / (product, hour bucket) pairs, like the real share tables
    pick = np.sort(rng.choice(N_PRODUCTS * 7, DOW_ROWS, replace=False))
    np.savez_compressed(out / "product_dow.npz", product_id=pids[pick // 7], order_dow=(pick % 7).astype(np.uint8), share=rng.random(DOW_ROWS))
    pick = np.sort(rng.choice(N_PRODUCTS * 6, HOUR_ROWS, replace=False))
    np.savez_compressed(out / "product_hour.npz", product_id=pids[pick // 6], hb=(pick % 6).astype(np.uint8), share=rng.random(HOUR_ROWS))

    # LightGBM LambdaRank with the frozen params / tree count on random data (structure only)
    X = rng.random((60_000, len(FEATURES))).astype(np.float32)
    y = (rng.random(60_000) < 0.08).astype(int)
    ds = lgb.Dataset(X, y, group=np.full(300, 200), feature_name=FEATURES)
    params = {"objective": "lambdarank", "metric": "ndcg", "eval_at": [10], "learning_rate": 0.1, "num_leaves": LEAVES,
              "min_data_in_leaf": 50, "deterministic": True, "num_threads": 1, "seed": 0, "verbose": -1}
    booster = lgb.train(params, ds, num_boost_round=N_TREES)
    booster.save_model(str(out / "m3_dummy.txt"))

    # synthetic request users (history + order metadata)
    H, O = {k: [] for k in ("user_id", "order_id", "order_number", "product_id", "add_to_cart_order")}, {k: [] for k in ("order_id", "user_id", "order_number", "order_dow", "order_hour_of_day", "days_since_prior_order")}
    oid = 1
    for u in range(1, N_USERS + 1):
        n_orders = int(np.clip(rng.geometric(1 / 10) + 2, 3, 99))
        staples = rng.choice(pids, 15, replace=False, p=weight)
        for o in range(1, n_orders + 1):
            k = int(np.clip(rng.poisson(9), 1, 60))
            items = np.unique(np.concatenate([rng.choice(staples, min(k, 6), replace=False), rng.choice(pids, k, p=weight)]))[:k]
            for pos, p in enumerate(items, 1):
                H["user_id"].append(u); H["order_id"].append(oid); H["order_number"].append(o); H["product_id"].append(int(p)); H["add_to_cart_order"].append(pos)
            O["order_id"].append(oid); O["user_id"].append(u); O["order_number"].append(o); O["order_dow"].append(int(rng.integers(0, 7)))
            O["order_hour_of_day"].append(int(rng.integers(6, 23))); O["days_since_prior_order"].append(np.nan if o == 1 else float(min(30, rng.integers(1, 31))))
            oid += 1
    np.savez_compressed(out / "req_history.npz", **{k: np.asarray(v) for k, v in H.items()})
    np.savez_compressed(out / "req_orders.npz", **{k: np.asarray(v) for k, v in O.items()})
    sizes = {p.name: p.stat().st_size for p in sorted(out.iterdir())}
    (out / "MANIFEST.json").write_text(json.dumps({"dummy": True, "note": "random values with real-model SHAPES; no Instacart data", "files_bytes": sizes,
                                                   "history_lines": len(H["user_id"]), "users": N_USERS}, indent=1), encoding="utf-8")
    print(json.dumps(sizes, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

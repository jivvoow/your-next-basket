"""Load evaluation inputs for a split (Phase 3-1)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ynb.data.interim import load_interim
from ynb.data.rules import unknown_category_product_ids
from ynb.data.split import Tables, dev_train_users, history_before_target
from ynb.evaluation.runner import EvalData
from ynb.recommend.popularity import popularity_ranking

ROOT = Path(__file__).resolve().parents[3]


def load_tables(interim_dir: Path | None = None) -> Tables:
    return Tables(
        load_interim(
            "orders", interim_dir=interim_dir,
            columns=["order_id", "user_id", "eval_set", "order_number", "order_dow", "order_hour_of_day", "days_since_prior_order"],
        ),
        load_interim("order_products__prior", interim_dir, columns=["order_id", "product_id", "add_to_cart_order"]),
        load_interim("order_products__train", interim_dir, columns=["order_id", "product_id", "add_to_cart_order"]),
    )


def load_eval_data(split: str = "val", fit_pct: int = 20, tables: Tables | None = None) -> EvalData:
    """Evaluation users/targets for `split`; fallback popularity fitted on the
    TRAIN development sample (fit_pct %) history only (D-005a, leakage check 3)."""
    users = pd.read_parquet(ROOT / "data/processed/users.parquet")
    targets = pd.read_parquet(ROOT / "data/processed/targets.parquet")
    tables = tables or load_tables()
    products = load_interim("products")
    unknown = frozenset(int(x) for x in unknown_category_product_ids(products, load_interim("aisles"), load_interim("departments")))
    fit_users = dev_train_users(users, fit_pct)
    hist = history_before_target(tables, users[users["user_id"].isin(fit_users)], groups=("train",))
    ev_users = users[users["group"] == split][["user_id", "n_prior_orders", "target_size"]].reset_index(drop=True)
    ev_targets = targets[targets["user_id"].isin(ev_users["user_id"])]
    return EvalData(ev_users, ev_targets, unknown, popularity_ranking(hist), len(products), split)

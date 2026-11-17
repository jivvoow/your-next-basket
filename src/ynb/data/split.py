"""Phase 2-4: customer-level split (D-001), Kaggle-test labelling (D-012),
target construction with repeat/new labels, and the *only* sanctioned way to
read purchase history.

Design rule: every builder receives the full `Tables` bundle — including the
target order contents (`tables.train`) — so the leakage tests can prove that
history/feature builders never read it (see ynb.data.leakage).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

SPLIT_GROUPS: tuple[str, ...] = ("train", "val", "test")
KAGGLE_TEST = "kaggle_test"
ALL_GROUPS: tuple[str, ...] = SPLIT_GROUPS + (KAGGLE_TEST,)

CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "data.json"


@dataclass(frozen=True)
class Tables:
    orders: pd.DataFrame  # all orders (prior / train / test)
    prior: pd.DataFrame  # products of prior orders (history)
    train: pd.DataFrame  # products of Kaggle-train target orders (labels only!)


@dataclass(frozen=True)
class SplitConfig:
    salt: str
    buckets: int
    train_pct: int
    val_pct: int
    test_pct: int

    def __post_init__(self) -> None:
        if self.train_pct + self.val_pct + self.test_pct != self.buckets:
            raise ValueError("train_pct + val_pct + test_pct must equal buckets")


@dataclass(frozen=True)
class SampleConfig:
    salt: str
    buckets: int
    pct: int


def load_sample_config(path: Path = CONFIG_PATH) -> SampleConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))["sample"]
    return SampleConfig(raw["salt"], raw["buckets"], raw["pct"])


def load_split_config(path: Path = CONFIG_PATH) -> SplitConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))["split"]
    return SplitConfig(raw["salt"], raw["buckets"], raw["train_pct"], raw["val_pct"], raw["test_pct"])


# ---------------------------------------------------------------- hashing


def stable_bucket(user_ids: Iterable[int], salt: str, buckets: int = 100) -> np.ndarray:
    """Deterministic bucket per user, independent of Python's per-process hash seed."""
    out = []
    for uid in user_ids:
        digest = hashlib.sha256(f"{salt}:{int(uid)}".encode()).digest()
        out.append(int.from_bytes(digest[:8], "big") % buckets)
    return np.asarray(out, dtype=np.int16)


def group_from_bucket(bucket: np.ndarray, cfg: SplitConfig) -> np.ndarray:
    return np.where(
        bucket < cfg.train_pct,
        "train",
        np.where(bucket < cfg.train_pct + cfg.val_pct, "val", "test"),
    )


# ---------------------------------------------------------------- users


def build_users(tables: Tables, cfg: SplitConfig) -> pd.DataFrame:
    """One row per user: target order, Kaggle eval_set, assigned group."""
    o = tables.orders
    last = o.loc[o.groupby("user_id")["order_number"].idxmax(), ["user_id", "order_id", "order_number", "eval_set"]]
    last = last.rename(
        columns={"order_id": "target_order_id", "order_number": "target_order_number", "eval_set": "kaggle_eval_set"}
    )
    n_prior = o[o["eval_set"] == "prior"].groupby("user_id").size().rename("n_prior_orders")
    users = last.merge(n_prior, on="user_id", how="left").sort_values("user_id").reset_index(drop=True)
    users["kaggle_eval_set"] = users["kaggle_eval_set"].astype(str)

    bucket = stable_bucket(users["user_id"], cfg.salt, cfg.buckets)
    is_labelled = (users["kaggle_eval_set"] == "train").to_numpy()
    users["split_bucket"] = pd.array(np.where(is_labelled, bucket, -1), dtype="int16")
    users["group"] = np.where(is_labelled, group_from_bucket(bucket, cfg), KAGGLE_TEST)
    users["group"] = pd.Categorical(users["group"], categories=list(ALL_GROUPS))
    users["n_prior_orders"] = users["n_prior_orders"].astype("uint8")
    return users[
        ["user_id", "group", "split_bucket", "kaggle_eval_set", "target_order_id", "target_order_number", "n_prior_orders"]
    ]


# ---------------------------------------------------------------- development sample (D-005 + D-005a)


def add_sample_bucket(users: pd.DataFrame, cfg: SampleConfig) -> pd.DataFrame:
    """Sample bucket for TRAIN-group users only (-1 for val/test/kaggle_test).

    Uses its own salt, independent of the split hash, so pct levels nest:
    20% subset of 40% subset of 60% subset of all train users.
    """
    out = users.copy()
    is_train = (out["group"] == "train").to_numpy()
    bucket = stable_bucket(out["user_id"], cfg.salt, cfg.buckets)
    out["sample_bucket"] = pd.array(np.where(is_train, bucket, -1), dtype="int16")
    return out


def dev_train_users(users: pd.DataFrame, pct: int) -> pd.Index:
    """Train users inside the development sample at `pct` percent (100 = all train users)."""
    if not 0 < pct <= 100:
        raise ValueError("pct must be in (0, 100]")
    mask = (users["group"] == "train") & (users["sample_bucket"] >= 0) & (users["sample_bucket"] < pct)
    return pd.Index(users.loc[mask, "user_id"], name="user_id")


# ---------------------------------------------------------------- history (feature input)


def history_before_target(
    tables: Tables,
    users: pd.DataFrame,
    groups: Iterable[str] = SPLIT_GROUPS,
    include_kaggle_test: bool = False,
) -> pd.DataFrame:
    """Purchase history strictly before each user's target order.

    The only function feature/statistics code should use to read history.
    Reads `tables.orders` and `tables.prior` only — never `tables.train`.
    `include_kaggle_test` exists for the D-012 comparison; default False (option A).
    """
    allowed = set(groups) | ({KAGGLE_TEST} if include_kaggle_test else set())
    u = users.loc[users["group"].isin(allowed), ["user_id", "target_order_number"]]
    o = tables.orders.loc[tables.orders["eval_set"] == "prior", ["order_id", "user_id", "order_number"]]
    o = o.merge(u, on="user_id", how="inner")
    o = o[o["order_number"] < o["target_order_number"]]  # explicit temporal guard
    h = tables.prior[["order_id", "product_id", "add_to_cart_order"]].merge(
        o[["order_id", "user_id", "order_number"]], on="order_id", how="inner"
    )
    return h[["user_id", "order_id", "order_number", "product_id", "add_to_cart_order"]].reset_index(drop=True)


def history_orders(
    tables: Tables,
    users: pd.DataFrame,
    groups: Iterable[str] = SPLIT_GROUPS,
    include_kaggle_test: bool = False,
) -> pd.DataFrame:
    """Order-level metadata (dow, hour, days_since_prior_order) of past orders only.

    Same temporal guard as history_before_target: the target order (and its
    dow/hour/interval) is never returned (D-016).
    """
    allowed = set(groups) | ({KAGGLE_TEST} if include_kaggle_test else set())
    u = users.loc[users["group"].isin(allowed), ["user_id", "target_order_number"]]
    cols = ["order_id", "user_id", "order_number", "order_dow", "order_hour_of_day", "days_since_prior_order"]
    o = tables.orders.loc[tables.orders["eval_set"] == "prior", cols].merge(u, on="user_id", how="inner")
    return o[o["order_number"] < o["target_order_number"]][cols].reset_index(drop=True)


# ---------------------------------------------------------------- targets (labels)


def build_targets(tables: Tables, users: pd.DataFrame) -> pd.DataFrame:
    """Target basket rows for labelled users with repeat/new labels (D-001 T1/T2).

    is_repeat = 1 if the user bought the product in any order before the target.
    Computed from history, NOT from Kaggle's `reordered` column.
    """
    labelled = users.loc[users["group"].isin(SPLIT_GROUPS), ["user_id", "target_order_id"]]
    t = tables.train[["order_id", "product_id"]].merge(
        labelled, left_on="order_id", right_on="target_order_id", how="inner"
    )
    hist_pairs = history_before_target(tables, users, groups=SPLIT_GROUPS)[["user_id", "product_id"]].drop_duplicates()
    hist_pairs["is_repeat"] = np.uint8(1)
    t = t.merge(hist_pairs, on=["user_id", "product_id"], how="left")
    t["is_repeat"] = t["is_repeat"].fillna(0).astype("uint8")
    return t[["user_id", "order_id", "product_id", "is_repeat"]].sort_values(["user_id", "product_id"]).reset_index(
        drop=True
    )


def add_target_summary(users: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    agg = targets.groupby("user_id").agg(target_size=("product_id", "size"), target_n_repeat=("is_repeat", "sum"))
    out = users.merge(agg, on="user_id", how="left")
    out["target_n_new"] = out["target_size"] - out["target_n_repeat"]
    for c in ("target_size", "target_n_repeat", "target_n_new"):
        out[c] = out[c].astype("UInt16")  # <NA> for kaggle_test users (no labels)
    return out

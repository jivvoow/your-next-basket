"""M3 feature builder (D-016). Definitions: docs/features.md.

build_features(tables, users, cand_user_ids, stats_user_ids, cf_model, with_context)
  -> one row per (user, candidate product), sorted by user_id then product_id.

* customer-side features use ONLY each customer's past orders (history_before_target / history_orders)
* product statistics use ONLY the past orders of `stats_user_ids` (train 20% sample)
* the target order (its products, weekday, hour, days-since-prior) is never read:
  tables.train is not touched here; history_orders() excludes the target order row.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ynb.data.split import Tables, history_before_target, history_orders
from ynb.models.m1_personal import score_history
from ynb.recommend.candidates import history_candidates, union_pool

LAMBDA = 0.8
CF_TOP_N = 100
HOUR_BUCKET = 4

BASE_FEATURES = [
    "up_m1_score", "up_freq", "up_orders_since_last", "up_freq_ratio", "up_in_history",
    "p_popularity", "p_repeat_buyer_rate", "p_aisle_id", "p_department_id", "p_is_unknown",
    "u_n_orders", "u_mean_basket", "u_median_interval", "u_capped_share",
    "src_personal", "src_item_cf", "cf_score", "cf_rank",
]
CONTEXT_FEATURES = [
    "ctx_u_mode_dow", "ctx_u_mode_dow_share", "ctx_u_mode_hour_bucket",
    "ctx_p_share_at_user_dow", "ctx_p_share_at_user_hour",
    "ctx_up_days_since_last", "ctx_up_mean_gap_days", "ctx_up_gap_ratio",
]
CATEGORICAL = ["p_aisle_id", "p_department_id", "ctx_u_mode_dow", "ctx_u_mode_hour_bucket"]


def feature_columns(with_context: bool) -> list[str]:
    return BASE_FEATURES + (CONTEXT_FEATURES if with_context else [])


def _subset(users: pd.DataFrame, ids: pd.Index) -> pd.DataFrame:
    return users[users["user_id"].isin(ids)]


def product_stats(tables: Tables, users: pd.DataFrame, stats_user_ids: pd.Index, products: pd.DataFrame, unknown: set[int]) -> pd.DataFrame:
    su = _subset(users, stats_user_ids)
    h = history_before_target(tables, su, groups=("train", "val", "test"))
    pop = h.groupby("product_id")["order_id"].nunique().rename("p_popularity")
    per_user = h.groupby(["product_id", "user_id"]).size()
    rbr = (per_user >= 2).groupby(level="product_id").mean().rename("p_repeat_buyer_rate")
    p = products.set_index("product_id")[["aisle_id", "department_id"]].rename(
        columns={"aisle_id": "p_aisle_id", "department_id": "p_department_id"}
    )
    out = p.join(pop).join(rbr)
    out["p_popularity"] = out["p_popularity"].fillna(0)
    out["p_is_unknown"] = out.index.isin(list(unknown)).astype("uint8")
    # weekday / hour-bucket purchase profile for context features
    ho = history_orders(tables, su, groups=("train", "val", "test"))[["order_id", "order_dow", "order_hour_of_day"]]
    hh = h[["order_id", "product_id"]].merge(ho, on="order_id")
    hh["hb"] = hh["order_hour_of_day"] // HOUR_BUCKET
    dow = hh.groupby(["product_id", "order_dow"]).size() / hh.groupby("product_id").size()
    hour = hh.groupby(["product_id", "hb"]).size() / hh.groupby("product_id").size()
    return out, dow.rename("share"), hour.rename("share")


def user_features(hist: pd.DataFrame, horders: pd.DataFrame) -> pd.DataFrame:
    g = horders.groupby("user_id")
    out = pd.DataFrame({"u_n_orders": g.size()})
    out["u_mean_basket"] = hist.groupby("user_id").size() / out["u_n_orders"]
    iv = horders.dropna(subset=["days_since_prior_order"])
    out["u_median_interval"] = iv.groupby("user_id")["days_since_prior_order"].median()
    out["u_capped_share"] = iv.assign(c=iv["days_since_prior_order"] == 30).groupby("user_id")["c"].mean()
    mode_dow = horders.groupby(["user_id", "order_dow"]).size().rename("n").reset_index()
    mode_dow = mode_dow.sort_values(["user_id", "n", "order_dow"], ascending=[True, False, True]).groupby("user_id").head(1)
    out["ctx_u_mode_dow"] = mode_dow.set_index("user_id")["order_dow"]
    out["ctx_u_mode_dow_share"] = mode_dow.set_index("user_id")["n"] / out["u_n_orders"]
    hb = horders.assign(hb=horders["order_hour_of_day"] // HOUR_BUCKET).groupby(["user_id", "hb"]).size().rename("n").reset_index()
    hb = hb.sort_values(["user_id", "n", "hb"], ascending=[True, False, True]).groupby("user_id").head(1)
    out["ctx_u_mode_hour_bucket"] = hb.set_index("user_id")["hb"]
    return out


def up_day_features(hist: pd.DataFrame, horders: pd.DataFrame) -> pd.DataFrame:
    """Cumulative days within the past; the gap to the (future) target order is excluded."""
    o = horders.sort_values(["user_id", "order_number"]).copy()
    o["cumday"] = o["days_since_prior_order"].fillna(0).groupby(o["user_id"]).cumsum()
    last_day = o.groupby("user_id")["cumday"].max().rename("last_day")
    h = hist[["user_id", "order_id", "product_id"]].merge(o[["order_id", "cumday"]], on="order_id")
    g = h.groupby(["user_id", "product_id"])["cumday"]
    f = pd.DataFrame({"first": g.min(), "last": g.max(), "n": g.size()}).reset_index().merge(last_day, on="user_id")
    f["ctx_up_days_since_last"] = f["last_day"] - f["last"]
    f["ctx_up_mean_gap_days"] = ((f["last"] - f["first"]) / (f["n"] - 1)).where(f["n"] >= 2)
    f["ctx_up_gap_ratio"] = f["ctx_up_days_since_last"] / f["ctx_up_mean_gap_days"].where(f["ctx_up_mean_gap_days"] > 0)
    return f[["user_id", "product_id", "ctx_up_days_since_last", "ctx_up_mean_gap_days", "ctx_up_gap_ratio"]]


def build_features(
    tables: Tables,
    users: pd.DataFrame,
    cand_user_ids: pd.Index,
    stats_user_ids: pd.Index,
    cf_model,
    products: pd.DataFrame,
    unknown: set[int],
    with_context: bool,
) -> pd.DataFrame:
    cu = _subset(users, cand_user_ids)
    uidx = pd.Index(cu["user_id"]).sort_values()
    groups = tuple(sorted(set(cu["group"].astype(str))))
    hist = history_before_target(tables, cu, groups=groups)
    horders = history_orders(tables, cu, groups=groups)
    pstats, p_dow, p_hour = product_stats(tables, users, stats_user_ids, products, unknown)
    return features_from_history(hist, horders, uidx, cf_model, pstats, p_dow, p_hour, with_context)


def features_from_history(
    hist: pd.DataFrame,
    horders: pd.DataFrame,
    uidx: pd.Index,
    cf_model,
    pstats: pd.DataFrame,
    p_dow: pd.Series,
    p_hour: pd.Series,
    with_context: bool,
) -> pd.DataFrame:
    """Shared core of batch training and per-request serving (same code path, D-020).

    hist / horders must already be restricted to orders before the target.
    """
    # candidates (D-015): history all + conditional M2-new top 100
    hc = history_candidates(hist, uidx, LAMBDA, None)
    cf = cf_model.top_n(hist, uidx, CF_TOP_N, "recency", exclude_history=True, lam=LAMBDA)
    pool = union_pool({"hist": hc, "cond": cf})
    pool = pool.rename(columns={"in_hist": "src_personal", "in_cond": "src_item_cf"})[["user_id", "product_id", "src_personal", "src_item_cf"]]

    sc = score_history(hist, LAMBDA).rename(
        columns={"score": "up_m1_score", "freq": "up_freq", "orders_since_last": "up_orders_since_last"}
    )
    x = pool.merge(sc[["user_id", "product_id", "up_m1_score", "up_freq", "up_orders_since_last"]], on=["user_id", "product_id"], how="left")
    x = x.merge(cf[["user_id", "product_id", "score", "rank"]].rename(columns={"score": "cf_score", "rank": "cf_rank"}), on=["user_id", "product_id"], how="left")
    uf = user_features(hist, horders)
    x = x.merge(uf, left_on="user_id", right_index=True, how="left")
    x["up_m1_score"] = x["up_m1_score"].fillna(0.0)
    x["up_freq"] = x["up_freq"].fillna(0).astype(float)
    x["up_freq_ratio"] = x["up_freq"] / x["u_n_orders"]
    x["up_in_history"] = (x["up_freq"] > 0).astype("uint8")

    x = x.merge(pstats, left_on="product_id", right_index=True, how="left")
    x["p_popularity"] = x["p_popularity"].fillna(0)

    if with_context:
        x = x.merge(up_day_features(hist, horders), on=["user_id", "product_id"], how="left")
        d = p_dow.reset_index().rename(columns={"order_dow": "ctx_u_mode_dow", "share": "ctx_p_share_at_user_dow"})
        x = x.merge(d, on=["product_id", "ctx_u_mode_dow"], how="left")
        hr = p_hour.reset_index().rename(columns={"hb": "ctx_u_mode_hour_bucket", "share": "ctx_p_share_at_user_hour"})
        x = x.merge(hr, on=["product_id", "ctx_u_mode_hour_bucket"], how="left")
        x[["ctx_p_share_at_user_dow", "ctx_p_share_at_user_hour"]] = x[["ctx_p_share_at_user_dow", "ctx_p_share_at_user_hour"]].fillna(0.0)

    cols = ["user_id", "product_id"] + feature_columns(with_context)
    out = x[cols].sort_values(["user_id", "product_id"], kind="mergesort").reset_index(drop=True)
    for c in ("src_personal", "src_item_cf"):
        out[c] = out[c].astype("uint8")
    for c in CATEGORICAL:
        if c in out.columns:
            out[c] = out[c].astype("float32")
    num = [c for c in out.columns if c not in ("user_id", "product_id")]
    out[num] = out[num].astype("float32")
    return out


def attach_labels(feats: pd.DataFrame, targets: pd.DataFrame) -> np.ndarray:
    t = targets[["user_id", "product_id"]].assign(label=1)
    return feats[["user_id", "product_id"]].merge(t, on=["user_id", "product_id"], how="left")["label"].fillna(0).astype(int).to_numpy()


def validate_groups(feats: pd.DataFrame, group_sizes: np.ndarray) -> None:
    """LambdaRank query groups: rows sorted by user, contiguous, one user per group."""
    if not feats["user_id"].is_monotonic_increasing:
        raise ValueError("rows must be sorted by user_id")
    sizes = feats.groupby("user_id", sort=True).size().to_numpy()
    if int(group_sizes.sum()) != len(feats) or not np.array_equal(sizes, group_sizes):
        raise ValueError("group sizes do not match contiguous user blocks")

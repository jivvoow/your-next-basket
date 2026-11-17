"""Faithful reasons for M3 (LightGBM) recommendations — D-020.

Method: LightGBM `pred_contrib=True` returns exact TreeSHAP contributions per
feature plus a bias term; their sum equals the model's raw score for that row
(verified by `check_additivity`). A reason sentence is produced ONLY for
features that (a) have a positive contribution for that item and (b) have an
item-level template; the sentence states the feature's actual value.
Nothing is said about features that did not push the score up.

Limits (stated in docs): SHAP explains the score relative to the model's
average output, not "why rank 1 beat rank 2"; correlated features share credit;
customer-level features shift every candidate of that customer and are not
used as item reasons; category ids have no meaningful sentence.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# item-level templates; each uses only values present in the feature row
TEMPLATES = {
    "up_m1_score": lambda r: f"최근 {int(r['u_n_orders'])}번 주문 중 {int(r['up_freq'])}번 구매",
    "up_freq": lambda r: f"지금까지 {int(r['up_freq'])}번 구매",
    "up_freq_ratio": lambda r: f"주문의 {r['up_freq_ratio']:.0%}에 포함",
    "up_orders_since_last": lambda r: "직전 주문에서 구매" if int(r["up_orders_since_last"]) == 1 else f"마지막 구매는 {int(r['up_orders_since_last'])}번 전 주문",
    "ctx_up_days_since_last": lambda r: "가장 최근 과거 주문에서도 구매" if int(r["ctx_up_days_since_last"]) == 0 else f"마지막 구매부터 가장 최근 과거 주문까지 {int(r['ctx_up_days_since_last'])}일",
    "ctx_up_gap_ratio": lambda r: f"평소 재구매 간격 대비 {r['ctx_up_gap_ratio']:.1f}배 경과",
    "cf_score": lambda r: f"함께 구매되는 상품 순위 {int(r['cf_rank'])}위",
    "cf_rank": lambda r: f"함께 구매되는 상품 순위 {int(r['cf_rank'])}위",
    "p_popularity": lambda r: f"학습 고객 {int(r['p_popularity']):,}건 주문에 포함된 상품",
    "p_repeat_buyer_rate": lambda r: f"구매자의 {r['p_repeat_buyer_rate']:.0%}가 다시 산 상품",
}


def contributions(booster, X: pd.DataFrame) -> pd.DataFrame:
    c = booster.predict(X, pred_contrib=True, num_iteration=booster.best_iteration or None)
    return pd.DataFrame(c, columns=list(X.columns) + ["bias"], index=X.index)


def check_additivity(booster, X: pd.DataFrame, contrib: pd.DataFrame) -> float:
    """Max |sum(contributions) - raw score| — must be ~0 for faithful explanations."""
    raw = booster.predict(X, raw_score=True, num_iteration=booster.best_iteration or None)
    return float(np.max(np.abs(contrib.sum(axis=1).to_numpy() - raw)))


def reasons(feat_row: pd.Series, contrib_row: pd.Series, top: int = 2) -> list[dict]:
    pos = contrib_row.drop("bias")
    pos = pos[(pos > 0) & pos.index.isin(list(TEMPLATES))].sort_values(ascending=False)
    out, seen = [], set()
    for f, v in pos.items():
        if pd.isna(feat_row.get(f)):
            continue
        text = TEMPLATES[f](feat_row)
        if text in seen:
            continue
        seen.add(text)
        out.append({"feature": f, "contribution": float(v), "text": text})
        if len(out) == top:
            break
    return out


def coverage_of_positive(contrib_row: pd.Series) -> float:
    """Share of the positive contribution mass carried by templated item-level features."""
    pos = contrib_row.drop("bias")
    pos = pos[pos > 0]
    return float(pos[pos.index.isin(list(TEMPLATES))].sum() / pos.sum()) if pos.sum() > 0 else float("nan")

"""Recommendation reasons generated from the values that produced the score.

Scores are shown as "추천 점수" (recommendation score), never as a probability.
"""

from __future__ import annotations

import pandas as pd


def explain_row(row: pd.Series, names: dict[int, str] | None = None) -> str:
    src = row["source"]
    if src == "item_cf":
        i = int(row["because_of"])
        label = (names or {}).get(i, f"상품 {i}")
        return f"'{label}'을(를) 구매한 고객이 함께 구매 (이 상품 추천 점수 중 {row['because_share']:.0%} 기여) · 추천 점수 {row['score']:.3f}"
    if src == "personal":
        when = "직전 주문" if int(row["orders_since_last"]) == 1 else f"{int(row['orders_since_last'])}번 전 주문"
        return (
            f"최근 {int(row['n_orders'])}번 주문 중 {int(row['freq'])}번 구매 · 마지막 구매는 {when}"
            f" · 최근성 가중 추천 점수 {row['score']:.2f}"
        )
    if src == "popularity":
        return f"전체 고객 구매 순위 {int(row['pop_rank'])}위 (학습 고객 {int(row['pop_count']):,}건 주문에 포함)"
    if src == "popularity_fallback":
        return "개인화 추천이 부족해 많이 구매된 상품으로 채움"
    return ""

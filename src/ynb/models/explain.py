"""Recommendation reasons generated from the values that produced the score.

Scores are shown as "추천 점수" (recommendation score), never as a probability.
"""

from __future__ import annotations

import pandas as pd

# Korean reading of a final digit decides the particle: 0 영, 1 일, 3 삼, 6 육, 7 칠, 8 팔 end in a consonant.
_DIGIT_HAS_FINAL = {"0": True, "1": True, "2": False, "3": True, "4": False, "5": False, "6": True, "7": True, "8": True, "9": False}


def object_particle(word: str) -> str:
    """'을' after a final consonant (받침), '를' after a vowel; '을(를)' when it cannot be decided.

    Hangul syllables: (code - 0xAC00) % 28 != 0 means the syllable has a final consonant.
    Digits use their Korean reading. Latin letters and symbols are ambiguous (e.g. English
    product names in the real data), so the neutral '을(를)' is kept for them.
    """
    w = word.rstrip()
    if not w:
        return "을(를)"
    ch = w[-1]
    if "가" <= ch <= "힣":
        return "을" if (ord(ch) - 0xAC00) % 28 else "를"
    if ch in _DIGIT_HAS_FINAL:
        return "을" if _DIGIT_HAS_FINAL[ch] else "를"
    return "을(를)"



def explain_row(row: pd.Series, names: dict[int, str] | None = None) -> str:
    src = row["source"]
    if src == "item_cf":
        i = int(row["because_of"])
        label = (names or {}).get(i, f"상품 {i}")
        return f"'{label}'{object_particle(label)} 구매한 고객이 함께 구매 (이 상품 추천 점수 중 {row['because_share']:.0%} 기여) · 추천 점수 {row['score']:.3f}"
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

"""Phase 4-7: Korean object particle + reason <-> computation consistency checks."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ynb.models.explain import explain_row, object_particle
from ynb.models.explain_m3 import TEMPLATES
from ynb.models.m1_personal import PersonalModel
from ynb.models.m2_itemcf import ItemCF
from ynb.serving.verify_reasons import check_m0, check_m1, check_m2, check_m3, render_m1, render_m2, sim_column_csr

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts" / "serving" / "synthetic"


# ---------------------------------------------------------------- particle
@pytest.mark.parametrize(
    "word, particle",
    [
        # final consonant (받침) -> 을
        ("베이컨", "을"), ("시금치 빵", "을"), ("무항생제 다진 소고기 김", "을"), ("떡볶이 떡", "을"), ("냉동 만두 1봉", "을"), ("햄", "을"),
        # no final consonant -> 를
        ("유기농 버터", "를"), ("그래놀라", "를"), ("아보카도", "를"), ("저지방 우유", "를"), ("시금치", "를"), ("대용량 콜라", "를"),
        # digits read in Korean: 1 일, 3 삼, 6 육, 7 칠, 8 팔, 0 영 -> 을 / 2 이, 4 사, 5 오, 9 구 -> 를
        ("생수 1", "을"), ("생수 2", "를"), ("생수 10", "을"), ("생수 5", "를"),
        # undecidable -> neutral form
        ("Milk", "을(를)"), ("", "을(를)"), ("상품(A)", "을(를)"),
    ],
)
def test_object_particle(word, particle):
    assert object_particle(word) == particle


def test_m2_sentence_uses_the_right_particle():
    row = pd.Series({"source": "item_cf", "because_of": 1, "because_share": 0.12, "score": 7.882})
    assert explain_row(row, {1: "그래놀라"}).startswith("'그래놀라'를 구매한 고객이 함께 구매")
    assert explain_row(row, {1: "베이컨"}).startswith("'베이컨'을 구매한 고객이 함께 구매")


# ---------------------------------------------------------------- M1
def hist(lists, user=9):
    rows = [(user, 100 + o, o, p) for o, items in enumerate(lists, start=1) for p in items]
    return pd.DataFrame(rows, columns=["user_id", "order_id", "order_number", "product_id"])


def m1_item(h, lam=0.9, pid=1):
    r = PersonalModel(lam).recommend(h, pd.Index([9]), np.arange(50, 70), k=3)
    row = r[r["product_id"] == pid].iloc[0]
    d = {"freq": int(row.freq), "n_orders": int(row.n_orders), "orders_since_last": int(row.orders_since_last), "lambda": lam}
    return {"rank": int(row["rank"]), "product_id": pid, "score": float(row.score), "source": "personal", "reason": render_m1(d, float(row.score)), "reason_detail": d}


def test_m1_consistent_item_passes_and_tampering_is_caught():
    h = hist([[1, 2], [1], [3], [1, 3]])
    it = m1_item(h)
    assert check_m1(it, h, 0.9) == []
    assert check_m1({**it, "score": it["score"] + 0.01}, h, 0.9)
    assert check_m1({**it, "reason_detail": {**it["reason_detail"], "freq": 2}}, h, 0.9)
    assert check_m1({**it, "reason": it["reason"].replace("3번 구매", "4번 구매")}, h, 0.9)
    assert check_m1({**it, "product_id": 99}, h, 0.9)


# ---------------------------------------------------------------- M2
def test_m2_consistent_item_passes_and_tampering_is_caught():
    train = hist([[1, 2], [1, 2], [3, 4], [3, 4], [1, 3], [2, 5], [1, 5]], user=1)
    cos = ItemCF("cosine", min_support=1).fit(train)
    h = hist([[1], [3]])
    r = cos.recommend(h, pd.Index([9]), np.arange(50, 70), k=3, weighting="recency", exclude_history=True, lam=0.9, explain=True)
    row = r[r["source"] == "item_cf"].iloc[0]
    names = {1: "그래놀라", 2: "베이컨", 3: "우유", 4: "버터", 5: "김"}
    d = {"because_of": int(row.because_of), "because_share": round(float(row.because_share), 6)}
    it = {"rank": 1, "product_id": int(row.product_id), "score": float(row.score), "source": "item_cf", "reason": render_m2(d, float(row.score), names), "reason_detail": d}
    S = sim_column_csr(cos.S)
    assert check_m2(it, h, 0.9, S, cos.products, names) == []
    assert check_m2({**it, "score": it["score"] * 1.01}, h, 0.9, S, cos.products, names)
    assert check_m2({**it, "reason_detail": {**d, "because_share": d["because_share"] / 2}}, h, 0.9, S, cos.products, names)
    other = 3 if d["because_of"] == 1 else 1
    assert check_m2({**it, "reason_detail": {**d, "because_of": other}}, h, 0.9, S, cos.products, names)
    wrong_particle = it["reason"].replace("'를", "'을") if "'를" in it["reason"] else it["reason"].replace("'을", "'를")
    assert check_m2({**it, "reason": wrong_particle}, h, 0.9, S, cos.products, names)
    assert check_m2({**it, "product_id": 1}, h, 0.9, S, cos.products, names)  # already bought


# ---------------------------------------------------------------- M3
def test_m3_checks_additivity_listed_contributions_and_text():
    feat = pd.Series({"up_m1_score": 3.0, "u_n_orders": 18, "up_freq": 9, "up_freq_ratio": 0.5, "p_popularity": 100.0})
    contrib = pd.Series({"up_m1_score": 1.5, "up_freq_ratio": 0.4, "p_popularity": -0.2, "bias": 0.3})
    score = float(contrib.sum())
    text = f"{TEMPLATES['up_m1_score'](feat)} · {TEMPLATES['up_freq_ratio'](feat)}"
    d = {"top_contributions": [{"feature": "up_m1_score", "value": 1.5}, {"feature": "up_freq_ratio", "value": 0.4}],
         "method": "TreeSHAP (pred_contrib)", "base_value": 0.3, "contrib_sum": 1.7}
    it = {"rank": 1, "product_id": 7, "score": score, "source": "personal", "reason": text, "reason_detail": d}
    assert check_m3(it, feat, contrib) == []
    assert check_m3({**it, "score": score + 0.1}, feat, contrib)  # breaks additivity
    swapped = {**d, "top_contributions": d["top_contributions"][::-1]}
    assert check_m3({**it, "reason_detail": swapped}, feat, contrib)
    assert check_m3({**it, "reason": "최근 18번 주문 중 9번 구매"}, feat, contrib)


# ---------------------------------------------------------------- M0
def test_m0_check():
    it = {"rank": 1, "product_id": 5, "score": 10.0, "source": "popularity",
          "reason": "전체 고객 구매 순위 1위 (학습 고객 2,641건 주문에 포함)", "reason_detail": {"pop_rank": 1, "pop_count": 2641}}
    assert check_m0(it, {5: 1}, {5: 2641}) == []
    assert check_m0(it, {5: 2}, {5: 2641})
    assert check_m0({**it, "reason": "전체 고객 구매 순위 1위"}, {5: 1}, {5: 2641})


# ---------------------------------------------------------------- exported artifacts
@pytest.mark.skipif(not (ART / "recommendations.json").exists(), reason="synthetic artifacts not generated")
def test_exported_m2_reasons_use_correct_particles_and_m3_sums_match():
    recs = json.loads((ART / "recommendations.json").read_text(encoding="utf-8"))["by_customer"]
    names = {p["product_id"]: p["name"] for p in json.loads((ART / "products.json").read_text(encoding="utf-8"))["products"]}
    seen = set()
    for c in recs.values():
        for it in c["discovery"]["M2_cosine"]:
            label = names[it["reason_detail"]["because_of"]]
            assert it["reason"].startswith(f"'{label}'{object_particle(label)} 구매한 고객이 함께 구매")
            assert "을(를)" not in it["reason"]
            seen.add(object_particle(label))
        for it in c["repeat"]["M3_B"]:
            d = it["reason_detail"]
            assert abs(d["base_value"] + d["contrib_sum"] - it["score"]) < 1e-5
    assert seen == {"을", "를"}  # both cases occur in the real export

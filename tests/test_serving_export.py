"""Phase 4-1 tests: JSON contract, playground reference algorithm, golden file, export run."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from ynb.recommend.session import recommend_for_basket
from ynb.serving import schema as S

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "playground_cases.json"
SYN_READY = (ROOT / "data" / "synthetic" / "processed" / "_manifest.json").exists()


def rec(rank, pid, source="personal", prov="PRECOMPUTED"):
    return {"rank": rank, "product_id": pid, "score": 1.0, "source": source, "provenance": prov, "model_version": "M1-test", "reason": "r", "reason_detail": {}}


def test_schema_rejects_duplicates_bad_ranks_bad_provenance_and_extra_fields():
    ok = {"repeat": {"M1": [rec(1, 5), rec(2, 6)]}, "discovery": {"M2_cosine": [rec(1, 7, "item_cf")]}}
    S.CustomerRecs.model_validate(ok)
    with pytest.raises(ValidationError):
        S.CustomerRecs.model_validate({"repeat": {"M1": [rec(1, 5), rec(2, 5)]}, "discovery": {}})
    with pytest.raises(ValidationError):
        S.CustomerRecs.model_validate({"repeat": {"M1": [rec(2, 5)]}, "discovery": {}})
    with pytest.raises(ValidationError):
        S.CustomerRecs.model_validate({"repeat": {"M1": [rec(1, 5, prov="GUESS")]}, "discovery": {}})
    with pytest.raises(ValidationError):
        S.RecItem.model_validate({**rec(1, 5), "probability": 0.9})  # no probability field allowed
    with pytest.raises(ValidationError):
        S.ProductsFile.model_validate({"dataset": "other", "dataset_version": "x", "products": []})


def test_session_reference_rules():
    nb = {1: [(10, 0.5), (11, 0.2)], 2: [(10, 0.25), (12, 0.2), (1, 0.9)], 3: []}
    out = recommend_for_basket([2, 1], nb, popularity=[1, 13, 14, 15], k=5)
    assert [r["product_id"] for r in out] == [10, 11, 12, 13, 14]  # 10: .75 ; 11 vs 12 tie .2 -> smaller id ; then popularity skipping basket
    assert out[0]["score"] == pytest.approx(0.75) and out[0]["because_of"] == 1  # largest single contribution
    assert [r["source"] for r in out] == ["item_cf"] * 3 + ["popularity_fallback"] * 2
    assert all(r["product_id"] not in (1, 2) for r in out)  # basket items never recommended
    assert [r["rank"] for r in out] == [1, 2, 3, 4, 5]
    assert recommend_for_basket([], nb, [5, 6], k=2)[0]["source"] == "popularity_fallback"


@pytest.mark.skipif(not GOLDEN.exists(), reason="golden file not generated yet")
def test_golden_cases_reproduce_from_their_own_neighbor_subset():
    g = json.loads(GOLDEN.read_text(encoding="utf-8"))
    nb = {int(k): [(int(x), float(s)) for x, s in v] for k, v in g["neighbors_subset"].items()}
    for case in g["cases"]:
        got = recommend_for_basket(case["basket"], nb, g["popularity_head"], g["k"])
        assert [r["product_id"] for r in got] == [r["product_id"] for r in case["expected"]]
        assert [r["score"] for r in got] == pytest.approx([r["score"] for r in case["expected"]], abs=1e-12)


@pytest.mark.skipif(not SYN_READY, reason="run scripts/run_synthetic_pipeline.py first")
def test_export_runs_and_validates(tmp_path):
    from ynb.serving.export import export_synthetic

    info = export_synthetic(out_dir=tmp_path / "out", golden_path=tmp_path / "golden.json")
    assert info["dataset"] == "synthetic" and info["m3_additivity_error"] < 1e-6
    for f in ("products", "categories", "customers", "recommendations", "neighbors", "metrics"):
        data = json.loads((tmp_path / "out" / f"{f}.json").read_text(encoding="utf-8"))
        assert data["dataset"] == "synthetic"
    recs = S.RecommendationsFile.model_validate_json((tmp_path / "out" / "recommendations.json").read_text(encoding="utf-8"))
    assert all(len(v) == recs.k for c in recs.by_customer.values() for v in list(c.repeat.values()) + list(c.discovery.values()))
    metrics = json.loads((tmp_path / "out" / "metrics.json").read_text(encoding="utf-8"))
    assert any("M1과 M3의 차이가 뚜렷하게 나타나지 않았습니다" in n for n in metrics["notes"])

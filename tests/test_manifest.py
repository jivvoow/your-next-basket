"""Phase 4-2 tests: manifest, model versions, publication gate.

Each failure case breaks exactly ONE rule (hashes are re-synced where needed),
so the test proves that specific rule blocks the build.
"""

import json
import shutil
from pathlib import Path

import pytest

from ynb.serving.manifest import MANIFEST, PublishGateError, sha256_bytes, verify_public_dir

ROOT = Path(__file__).resolve().parents[1]
SYN_READY = (ROOT / "data" / "synthetic" / "processed" / "_manifest.json").exists()
pytestmark = pytest.mark.skipif(not SYN_READY, reason="run scripts/run_synthetic_pipeline.py first")


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    from ynb.serving.export import export_synthetic

    base = tmp_path_factory.mktemp("export")
    info = export_synthetic(out_dir=base / "public", golden_path=base / "golden.json")
    return base / "public", info


@pytest.fixture(scope="module")
def names():
    from ynb.synthetic.catalog import build_catalog

    cat = build_catalog(400)
    return dict(zip(cat.products["product_id"].astype(int), cat.products["product_name"]))


@pytest.fixture
def pub(exported, tmp_path):
    d = tmp_path / "public"
    shutil.copytree(exported[0], d)
    return d


def load(d, f):
    return json.loads((d / f).read_text(encoding="utf-8"))


def save(d, f, obj, resync=True):
    (d / f).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    if resync and f != MANIFEST:
        m = load(d, MANIFEST)
        m["files"][f]["sha256"] = sha256_bytes((d / f).read_bytes())
        m["files"][f]["bytes"] = (d / f).stat().st_size
        (d / MANIFEST).write_text(json.dumps(m), encoding="utf-8")


def blocked(d, names, match):
    with pytest.raises(PublishGateError, match=match):
        verify_public_dir(d, expected_catalog_names=names)


# ---------------------------------------------------------------- normal


def test_valid_export_passes_and_every_record_has_manifest_version(pub, names):
    m = verify_public_dir(pub, expected_catalog_names=names)
    assert m.dataset == "synthetic" and m.dataset_version == "synthetic-v1"
    assert set(m.models) == {"M0", "M1", "M2_cosine", "M3_B"}
    recs = load(pub, "recommendations.json")
    versions = {k: v.model_version for k, v in m.models.items()}
    for c in recs["by_customer"].values():
        for sec in ("repeat", "discovery"):
            for model, items in c[sec].items():
                assert {it["model_version"] for it in items} == {versions[model]}
    assert m.inputs["configs/synthetic.json"] and m.git_commit is None or isinstance(m.git_commit, str)


def test_model_versions_are_reproducible(exported, tmp_path):
    from ynb.serving.export import export_synthetic

    again = export_synthetic(out_dir=tmp_path / "again", golden_path=tmp_path / "g.json")
    assert again["model_versions"] == exported[1]["model_versions"]
    m1 = load(exported[0], MANIFEST)["files"]
    m2 = load(tmp_path / "again", MANIFEST)["files"]
    assert {f: e["sha256"] for f, e in m1.items()} == {f: e["sha256"] for f, e in m2.items()}


# ---------------------------------------------------------------- dataset mismatch


def test_manifest_dataset_not_synthetic_is_blocked(pub, names):
    m = load(pub, MANIFEST)
    m["dataset"] = "instacart"
    save(pub, MANIFEST, m)
    blocked(pub, names, "only 'synthetic'")


def test_file_dataset_not_synthetic_is_blocked(pub, names):
    f = load(pub, "customers.json")
    f["dataset"] = "instacart"
    save(pub, "customers.json", f)
    blocked(pub, names, "customers.json: dataset")


# ---------------------------------------------------------------- model version mismatch


def test_record_model_version_mismatch_is_blocked(pub, names):
    r = load(pub, "recommendations.json")
    first = next(iter(r["by_customer"]))
    r["by_customer"][first]["repeat"]["M3_B"][0]["model_version"] = "M3_B-000000000000"
    save(pub, "recommendations.json", r)  # hash re-synced: only the version rule can catch it
    blocked(pub, names, "model_version")


def test_neighbors_model_version_mismatch_is_blocked(pub, names):
    n = load(pub, "neighbors.json")
    n["model_version"] = "M2_cosine-stale"
    save(pub, "neighbors.json", n)
    blocked(pub, names, "neighbors.json model_version")


# ---------------------------------------------------------------- tampering


def test_tampered_artifact_is_blocked(pub, names):
    p = load(pub, "products.json")
    p["products"][0]["popularity_rank"] = 999
    save(pub, "products.json", p, resync=False)
    blocked(pub, names, "SHA-256 differs")


# ---------------------------------------------------------------- manifest missing / incomplete


def test_missing_manifest_is_blocked(pub, names):
    (pub / MANIFEST).unlink()
    blocked(pub, names, "manifest.json is missing")


@pytest.mark.parametrize("field", ["dataset", "models", "files", "inputs", "dataset_version"])
def test_manifest_missing_required_field_is_blocked(pub, names, field):
    m = load(pub, MANIFEST)
    del m[field]
    save(pub, MANIFEST, m)
    blocked(pub, names, "manifest invalid or missing required fields")


# ---------------------------------------------------------------- real-data intrusion


def test_stray_real_data_output_is_blocked(pub, names):
    (pub / "instacart_recommendations.json").write_text('{"dataset": "instacart"}', encoding="utf-8")
    blocked(pub, names, "unexpected files")


def test_non_json_model_file_is_blocked(pub, names):
    (pub / "m3_B.txt").write_text("tree", encoding="utf-8")
    blocked(pub, names, "unexpected files")


def test_subdirectory_is_blocked(pub, names):
    (pub / "instacart").mkdir()
    blocked(pub, names, "sub-directories")


def test_real_product_name_is_blocked(pub, names):
    p = load(pub, "products.json")
    p["products"][0]["name"] = "Banana"  # a name that is not in the synthetic catalog
    save(pub, "products.json", p)
    blocked(pub, names, "frozen synthetic catalog")


def test_schema_requires_model_version():
    from pydantic import ValidationError

    from ynb.serving import schema as S

    with pytest.raises(ValidationError):
        S.RecItem.model_validate({"rank": 1, "product_id": 1, "score": 1.0, "source": "personal", "provenance": "PRECOMPUTED", "reason": "r", "reason_detail": {}})

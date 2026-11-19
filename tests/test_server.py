"""Phase 5: FastAPI server (D-018 option A) — LIVE equals PRECOMPUTED, synthetic-only bundle, failure modes.

Needs the synthetic export (`scripts/export_serving.py --dataset synthetic`); skipped otherwise.
"""

import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "artifacts" / "serving" / "synthetic"
BUNDLE = ROOT / "artifacts" / "serving" / "synthetic_server"
READY = (PUB / "recommendations.json").exists() and (BUNDLE / "server_manifest.json").exists()
pytestmark = pytest.mark.skipif(not READY, reason="synthetic export not built")

fastapi_testclient = pytest.importorskip("fastapi.testclient")


def _client(monkeypatch, bundle_dir: Path | None = None, origins: str | None = None):
    if bundle_dir is not None:
        monkeypatch.setenv("YNB_BUNDLE_DIR", str(bundle_dir))
    if origins is not None:
        monkeypatch.setenv("YNB_ALLOWED_ORIGINS", origins)
    sys.modules.pop("server.app", None)
    mod = importlib.import_module("server.app")
    return fastapi_testclient.TestClient(mod.app), mod


@pytest.fixture(scope="module")
def precomputed():
    return json.loads((PUB / "recommendations.json").read_text(encoding="utf-8"))["by_customer"]


@pytest.fixture(scope="module")
def manifest():
    return json.loads((PUB / "manifest.json").read_text(encoding="utf-8"))


def strip(items):
    return [{k: v for k, v in x.items() if k != "provenance"} for x in items]


def test_live_equals_precomputed_for_every_demo_customer(monkeypatch, precomputed):
    c, _ = _client(monkeypatch)
    assert len(precomputed) == 24
    for did, recs in precomputed.items():
        r = c.get(f"/api/recommendations/{did}")
        assert r.status_code == 200, did
        body = r.json()
        assert body["dataset"] == "synthetic" and body["demo_id"] == did
        for sec, model in (("repeat", "M1"), ("repeat", "M0"), ("discovery", "M2_cosine")):
            live = body[sec][model]
            assert all(x["provenance"] == "LIVE" for x in live)
            assert strip(live) == strip(recs[sec][model]), f"{did}/{model}"
        assert "M3_B" not in body["repeat"]  # M3-B stays precomputed (D-018 A)
        assert r.headers["cache-control"] == "no-store" and "m2;dur=" in r.headers["server-timing"]


def test_health_reports_synthetic_and_the_public_manifest_versions(monkeypatch, manifest):
    c, _ = _client(monkeypatch)
    h = c.get("/api/health").json()
    assert h["status"] == "ok" and h["dataset"] == "synthetic"
    assert h["model_versions"] == {m: manifest["models"][m]["model_version"] for m in ("M0", "M1", "M2_cosine")}
    assert h["startup_ms"]["load"] > 0


@pytest.mark.parametrize("bad", ["D99", "D1", "x", "..%2F..%2Fsecret", "D01;drop"])
def test_unknown_or_malformed_customer_is_404(monkeypatch, bad):
    c, _ = _client(monkeypatch)
    assert c.get(f"/api/recommendations/{bad}").status_code == 404


def test_only_get_from_allowed_origins(monkeypatch):
    c, _ = _client(monkeypatch, origins="https://demo.example")
    ok = c.get("/api/health", headers={"Origin": "https://demo.example"})
    assert ok.headers.get("access-control-allow-origin") == "https://demo.example"
    other = c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers
    assert c.post("/api/recommendations/D01").status_code == 405


def _copy(tmp_path) -> Path:
    d = tmp_path / "bundle"
    shutil.copytree(BUNDLE, d)
    return d


def test_tampered_bundle_makes_every_endpoint_503(monkeypatch, tmp_path):
    d = _copy(tmp_path)
    p = d / "server_bundle.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta["customers"]["D01"][0][1] = meta["customers"]["D01"][1][1]
    p.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    c, mod = _client(monkeypatch, bundle_dir=d)
    assert "SHA-256" in mod.BUNDLE_ERROR
    assert c.get("/api/health").status_code == 503
    assert c.get("/api/recommendations/D01").status_code == 503


def test_non_synthetic_or_extra_files_are_refused(monkeypatch, tmp_path):
    d = _copy(tmp_path)
    m = json.loads((d / "server_manifest.json").read_text())
    m["dataset"] = "instacart"
    (d / "server_manifest.json").write_text(json.dumps(m))
    _, mod = _client(monkeypatch, bundle_dir=d)
    assert "not synthetic" in mod.BUNDLE_ERROR

    d2 = tmp_path / "b2"
    shutil.copytree(BUNDLE, d2)
    (d2 / "real_model.txt").write_text("x")
    _, mod = _client(monkeypatch, bundle_dir=d2)
    assert "unexpected files" in mod.BUNDLE_ERROR


def test_missing_bundle_is_503_not_a_crash(monkeypatch, tmp_path):
    c, mod = _client(monkeypatch, bundle_dir=tmp_path / "nowhere")
    assert mod.CORE is None and c.get("/api/recommendations/D01").status_code == 503


def test_server_never_imports_lightgbm():
    out = subprocess.run([sys.executable, "-c", "import sys; import server.app; print('lightgbm' in sys.modules)"],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"

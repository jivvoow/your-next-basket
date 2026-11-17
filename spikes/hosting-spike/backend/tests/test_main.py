from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health_reports_instance_and_platform():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["platform"] in {"local", "vercel", "render"}
    assert len(body["instance_id"]) == 8
    assert body["request_index"] >= 1


def test_every_recommendation_is_labelled_dummy():
    r1 = client.get("/api/recs", params={"customer": "demo-1", "k": 5}).json()
    r2 = client.post("/api/basket/recs", json={"items": ["a", "b"], "k": 3}).json()
    for body in (r1, r2):
        assert body["source"] == "dummy"
        assert all(item["name"].startswith("Dummy") for item in body["items"])
    assert len(r1["items"]) == 5
    assert len(r2["items"]) == 3


def test_dummy_output_is_deterministic_and_order_independent():
    a = client.post("/api/basket/recs", json={"items": ["x", "y"]}).json()
    b = client.post("/api/basket/recs", json={"items": ["y", "x"]}).json()
    assert a["items"] == b["items"]


def test_k_is_clamped_and_validated():
    assert len(client.get("/api/recs", params={"k": 999}).json()["items"]) == 50
    assert client.post("/api/basket/recs", json={"items": [], "k": 0}).status_code == 422


def test_timing_headers_present():
    r = client.get("/health")
    assert float(r.headers["X-Process-Time-Ms"]) >= 0
    assert r.headers["X-Instance-Id"]

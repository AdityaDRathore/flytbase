from pathlib import Path

from fastapi.testclient import TestClient

from daybook.app import create_app


def test_health_and_core_endpoints(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "api.db", autorun=True))
    health = client.get("/api/health").json()
    assert health["ok"] is True
    assert health["mode"] in {"live_ai", "deterministic_fallback"}

    logs = client.get("/api/logs").json()["logs"]
    assert any(item["text"] == "Blue Ford F150 spotted at garage, 12:00." for item in logs)

    alerts = client.get("/api/alerts").json()
    assert any(a["title"] == "Person loitering at main gate, 00:01." for a in alerts["alerts"])
    assert any(i["severity"] == "critical" for i in alerts["incidents"])

    frames = client.get("/api/frames", params={"object": "truck"}).json()["frames"]
    assert frames

    coverage = client.get("/api/coverage", params={"at": "2026-12-19T13:00:00+05:30"}).json()
    south = next(z for z in coverage["zones"] if z["zone_id"] == "south_fence")
    assert south["status"] == "unobserved"

    asked = client.post("/api/ask", json={"question": "What objects were in the video?"}).json()
    assert asked["answer"]
    assert asked["citations"]
    assert asked["mode"] in {"live_ai", "deterministic_fallback"}


def test_analyze_image_fallback(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "api.db", autorun=True))
    response = client.post("/api/analyze-image", files={"file": ("frame.jpg", b"not-an-image", "image/jpeg")})
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] in {"live_ai", "deterministic_fallback"}
    if payload["mode"] == "deterministic_fallback":
        assert payload["detail"]

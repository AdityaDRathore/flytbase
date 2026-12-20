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


def test_live_event_injection_telemetry_override(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "api.db", autorun=True))
    response = client.post(
        "/api/inject",
        json={
            "caption": "Emergency: person climbing at the loading bay",
            "zone_id": "south_fence",
            "ts": "2026-12-19T18:12:00+05:30",
            "battery_pct": 61,
            "flight_state": "patrol",
        },
    )
    assert response.status_code == 200
    frame = response.json()["frame"]
    assert frame["caption_zone_claim"] == "loading_bay"
    assert frame["zone_id"] == "south_fence"
    assert frame["zone_mismatch"] is True
    stored = client.get("/api/frames", params={"zone": "south_fence"}).json()["frames"]
    assert any(item["frame_id"] == frame["frame_id"] for item in stored)


def test_analyze_image_fallback(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "api.db", autorun=True))
    response = client.post("/api/analyze-image", files={"file": ("frame.jpg", b"not-an-image", "image/jpeg")})
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] in {"live_ai", "deterministic_fallback"}
    if payload["mode"] == "deterministic_fallback":
        assert payload["detail"]


def test_dotenv_loads_gemini_key(tmp_path: Path, monkeypatch) -> None:
    from daybook.envload import load_dotenv

    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=test-key-from-dotenv\n")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    load_dotenv(env_file)
    assert __import__("os").environ["GEMINI_API_KEY"] == "test-key-from-dotenv"


def test_live_ai_failure_falls_back_without_500(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "invalid-rate-limited-key")
    monkeypatch.setattr("daybook.analyst.generate_text", lambda prompt: None)
    monkeypatch.setattr("daybook.app.analyze_image", lambda image_bytes, mime_type="image/jpeg": None)
    client = TestClient(create_app(tmp_path / "api.db", autorun=True))

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["mode"] == "live_ai"

    summary = client.get("/api/summary")
    assert summary.status_code == 200
    assert summary.json()["mode"] == "deterministic_fallback"
    assert "south fence was never observed" in summary.json()["summary"]

    asked = client.post("/api/ask", json={"question": "Was the south fence clear today?"})
    assert asked.status_code == 200
    assert asked.json()["mode"] == "deterministic_fallback"
    assert "unobserved" in asked.json()["answer"].lower()

    analyzed = client.post(
        "/api/analyze-image",
        files={"file": ("frame.jpg", b"not-an-image", "image/jpeg")},
        data={"caption": "person in dark clothing standing at the main gate"},
    )
    assert analyzed.status_code == 200
    assert analyzed.json()["mode"] == "deterministic_fallback"

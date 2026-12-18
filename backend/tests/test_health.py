from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok(monkeypatch) -> None:
    monkeypatch.setenv("FACE_LIVENESS_ENABLED", "true")
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_warns_when_liveness_is_disabled(monkeypatch) -> None:
    monkeypatch.setenv("FACE_LIVENESS_ENABLED", "false")
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    corps = response.json()
    assert corps["status"] == "ok"
    assert "FACE_LIVENESS_ENABLED=false" in corps["avertissement"]

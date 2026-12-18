from fastapi.testclient import TestClient

from cepi_api.main import app


def test_health_reaches_the_database() -> None:
    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"

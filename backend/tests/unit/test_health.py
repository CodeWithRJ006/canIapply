from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app

client = TestClient(app)


def test_health_endpoint_db_true() -> None:
    mock_db = MagicMock()
    mock_db.execute.return_value = None

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["db"] is True
        assert data["version"] == "dev"
        # Verify security headers
        assert response.headers.get("x-content-type-options") == "nosniff"
        assert response.headers.get("x-frame-options") == "DENY"
        assert response.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
        # Verify request id
        assert "x-request-id" in response.headers
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_db_false() -> None:
    mock_db = MagicMock()
    mock_db.execute.side_effect = Exception("DB Connection Refused")

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "degraded"
        assert data["db"] is False
        assert data["error"]["code"] == "database_unavailable"
    finally:
        app.dependency_overrides.clear()


def test_custom_request_id() -> None:
    mock_db = MagicMock()
    mock_db.execute.return_value = None

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/health", headers={"X-Request-ID": "custom-req-id-12345"})
        assert response.status_code == 200
        assert response.headers.get("x-request-id") == "custom-req-id-12345"
    finally:
        app.dependency_overrides.clear()


def test_request_body_size_limit() -> None:
    # 2MB is 2 * 1024 * 1024 = 2097152 bytes. Send header indicating larger body.
    response = client.post(
        "/api/fit",
        content="x",
        headers={"Content-Length": "3000000", "Content-Type": "application/json"},
    )
    assert response.status_code == 413
    data = response.json()
    assert data["error"]["code"] == "request_too_large"
    assert "2MB" in data["error"]["message"]


def test_error_envelope_format_and_no_stack_trace() -> None:
    response = client.get("/api/non-existent-route")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "not_found"
    assert "traceback" not in response.text

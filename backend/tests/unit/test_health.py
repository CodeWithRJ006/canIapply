from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app

client = TestClient(app)


def test_health_endpoint_db_true() -> None:
    mock_db = MagicMock()
    # Mock executing text("SELECT 1") successfully
    mock_db.execute.return_value = None

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["db"] is True
        assert data["version"] == "dev"
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_db_false() -> None:
    mock_db = MagicMock()
    mock_db.execute.side_effect = Exception("DB Connection Refused")

    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["db"] is False
    finally:
        app.dependency_overrides.clear()

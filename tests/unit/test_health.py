"""
Unit tests for health endpoints.
"""

from datetime import datetime

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"
TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def setup_test_env(monkeypatch):
    """Set up test environment variables for all tests in this module."""
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")


def get_test_app():
    """Create a fresh app instance for testing to avoid import-time initialization issues."""
    from src.app_factory import create_app

    return create_app()


@pytest.fixture
def client():
    """Create test client."""
    app = get_test_app()

    return TestClient(app)


def test_health_endpoint(client):
    """Test /health endpoint returns 200 OK."""
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("healthy", "ok")
    assert "timestamp" in data

    # Verify timestamp is valid ISO format
    timestamp = datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
    assert isinstance(timestamp, datetime)


def test_status_endpoint(client):
    """Test /status endpoint returns detailed information."""
    response = client.get("/status")

    assert response.status_code == 200
    data = response.json()

    # Check required fields
    assert data["status"] in ["healthy", "degraded"]
    assert "timestamp" in data
    assert data["version"] == "0.1.0"
    assert "database" in data
    assert "uptime_seconds" in data

    # Check database status
    db = data["database"]
    assert "connected" in db
    assert "status" in db

    # Uptime should be positive
    assert data["uptime_seconds"] >= 0


def test_status_includes_database_check(client):
    """Test /status includes database connection check."""
    response = client.get("/status")

    assert response.status_code == 200
    data = response.json()

    # Database should be checked
    assert "database" in data
    db_status = data["database"]
    assert isinstance(db_status, dict)
    assert "connected" in db_status
    assert "status" in db_status


def test_root_endpoint(client):
    """Test root endpoint returns API information."""
    response = client.get("/")

    assert response.status_code == 200
    data = response.json()

    assert "name" in data
    assert "version" in data
    assert "docs" in data
    assert "health" in data
    assert "status" in data


def test_health_response_format(client):
    """Test health response follows schema."""
    response = client.get("/health")
    data = response.json()

    # Should only have status and timestamp
    assert len(data) == 2
    assert isinstance(data["status"], str)
    assert isinstance(data["timestamp"], str)


def test_status_response_format(client):
    """Test status response follows schema."""
    response = client.get("/status")
    data = response.json()

    # Check types
    assert isinstance(data["status"], str)
    assert isinstance(data["timestamp"], str)
    assert isinstance(data["version"], str)
    assert isinstance(data["database"], dict)
    assert isinstance(data["uptime_seconds"], (int, float))


def test_request_id_in_headers(client):
    """Test request ID is added to response headers."""
    response = client.get("/health")

    assert "x-request-id" in response.headers
    request_id = response.headers["x-request-id"]
    assert len(request_id) > 0  # Should be a UUID


def test_multiple_requests_different_ids(client):
    """Test each request gets unique request ID."""
    response1 = client.get("/health")
    response2 = client.get("/health")

    id1 = response1.headers.get("x-request-id")
    id2 = response2.headers.get("x-request-id")

    assert id1 != id2

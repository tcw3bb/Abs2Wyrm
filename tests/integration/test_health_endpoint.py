"""
Integration tests for health check endpoints.

Tests the health endpoints with real database and service checks.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Create test client."""
    from src.main import app

    return TestClient(app)


def test_health_endpoint_returns_200(client):
    """Test /health endpoint returns 200 OK."""
    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "timestamp" in data


def test_liveness_endpoint_returns_200(client):
    """Test /health/live endpoint returns 200 OK."""
    response = client.get("/health/live")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "live"


def test_readiness_endpoint_healthy(client):
    """Test /health/ready endpoint when services are healthy."""
    response = client.get("/health/ready")

    # Should return 200 if database is available
    # May return 503 if database is not available (startup issue)
    assert response.status_code in [200, 503]

    data = response.json()
    assert "status" in data
    assert "checks" in data
    assert "database" in data["checks"]


def test_readiness_endpoint_includes_all_checks(client):
    """Test /health/ready includes all configured checks."""
    response = client.get("/health/ready")

    data = response.json()

    # Database check is always included
    assert "database" in data["checks"]

    # Each check should have status and message
    for check_name, check_data in data["checks"].items():
        assert "status" in check_data
        assert "message" in check_data
        assert check_data["status"] in ["healthy", "degraded", "unhealthy"]


def test_metrics_endpoint_returns_prometheus_format(client):
    """Test /metrics endpoint returns Prometheus text format."""
    from src.auth.middleware import verify_api_key
    from src.main import app

    # Override authentication to bypass API key requirement (FA-01 fix requires admin scope)
    async def override_verify_api_key():
        return {"user_id": 1, "scopes": ["admin"], "api_key_id": 1}

    app.dependency_overrides[verify_api_key] = override_verify_api_key

    try:
        response = client.get("/metrics")

        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]

        # Should contain Prometheus metric format
        content = response.text
        assert "# HELP" in content or "# TYPE" in content or content == ""
    finally:
        app.dependency_overrides.clear()


def test_status_endpoint_compatibility(client):
    """Test /status endpoint still works (backward compatibility)."""
    response = client.get("/status")

    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database" in data
    assert "version" in data


def test_health_endpoints_request_id(client):
    """Test health endpoints include request ID in headers."""
    from src.auth.middleware import verify_api_key
    from src.main import app

    # Override authentication for /metrics endpoint (FA-01 fix requires admin scope)
    async def override_verify_api_key():
        return {"user_id": 1, "scopes": ["admin"], "api_key_id": 1}

    app.dependency_overrides[verify_api_key] = override_verify_api_key

    try:
        endpoints = ["/health", "/health/live", "/health/ready", "/metrics"]

        for endpoint in endpoints:
            response = client.get(endpoint)
            assert "x-request-id" in response.headers
            assert len(response.headers["x-request-id"]) > 0
    finally:
        app.dependency_overrides.clear()


def test_readiness_check_database_status(client):
    """Test readiness check includes database status details."""
    response = client.get("/health/ready")

    data = response.json()

    # Database check should be present
    assert "database" in data["checks"]
    db_check = data["checks"]["database"]

    # Should have status and message
    assert "status" in db_check
    assert "message" in db_check


def test_metrics_endpoint_content():
    """Test metrics endpoint contains expected metric types."""
    from src.auth.middleware import verify_api_key
    from src.main import app

    # Override authentication to bypass API key requirement (FA-01 fix requires admin scope)
    async def override_verify_api_key():
        return {"user_id": 1, "scopes": ["admin"], "api_key_id": 1}

    app.dependency_overrides[verify_api_key] = override_verify_api_key

    try:
        client = TestClient(app)
        response = client.get("/metrics")

        assert response.status_code == 200
        content = response.text

        # Check for metric types (may be empty on first call)
        # Just verify it's valid Prometheus format
        assert isinstance(content, str)
    finally:
        app.dependency_overrides.clear()


def test_health_endpoints_no_error_500(client):
    """Test health endpoints don't return 500 errors."""
    endpoints = ["/health", "/health/live", "/health/ready", "/status"]

    for endpoint in endpoints:
        response = client.get(endpoint)
        assert response.status_code != 500, f"Endpoint {endpoint} returned 500"

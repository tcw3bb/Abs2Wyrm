"""
Unit tests for security headers middleware.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.middleware.security_headers import SecurityHeadersMiddleware


@pytest.fixture
def app():
    """Create test FastAPI application."""
    app = FastAPI()

    @app.get("/test")
    async def test_endpoint():
        return {"message": "test"}

    @app.get("/test-custom-header")
    async def test_custom_header():
        """Endpoint that sets its own security header."""
        from fastapi import Response

        response = Response(content='{"message": "custom"}')
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        return response

    return app


@pytest.fixture
def client(app):
    """Create test client with security headers middleware enabled."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
    )
    return TestClient(app)


def test_all_security_headers_present(client):
    """Test that all required security headers are added to response."""
    response = client.get("/test")

    assert response.status_code == 200

    # Check all security headers are present
    assert "X-Frame-Options" in response.headers
    assert "X-Content-Type-Options" in response.headers
    assert "X-XSS-Protection" in response.headers
    assert "Content-Security-Policy" in response.headers
    assert "Referrer-Policy" in response.headers
    assert "Permissions-Policy" in response.headers


def test_x_frame_options_header(client):
    """Test X-Frame-Options header is set correctly."""
    response = client.get("/test")

    assert response.headers["X-Frame-Options"] == "DENY"


def test_x_content_type_options_header(client):
    """Test X-Content-Type-Options header is set correctly."""
    response = client.get("/test")

    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_x_xss_protection_header(client):
    """Test X-XSS-Protection header is set correctly."""
    response = client.get("/test")

    assert response.headers["X-XSS-Protection"] == "1; mode=block"


def test_referrer_policy_header(client):
    """Test Referrer-Policy header is set correctly."""
    response = client.get("/test")

    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_permissions_policy_header(client):
    """Test Permissions-Policy header is set correctly."""
    response = client.get("/test")

    expected = "geolocation=(), microphone=(), camera=(), payment=()"
    assert response.headers["Permissions-Policy"] == expected


def test_csp_header_format(client):
    """Test Content-Security-Policy header format."""
    response = client.get("/test")

    csp = response.headers["Content-Security-Policy"]

    # Check CSP contains expected directives
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    # Note: 'unsafe-inline' is NOT present in production mode (allow_unsafe_inline_styles=False by default)
    assert "style-src 'self'" in csp
    assert "img-src 'self' data:" in csp
    assert "font-src 'self'" in csp
    assert "connect-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp


def test_csp_unsafe_inline_in_dev_mode(app):
    """Test that CSP includes 'unsafe-inline' when allow_unsafe_inline_styles=True."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
        allow_unsafe_inline_styles=True,  # Simulate dev_mode
    )
    client = TestClient(app)
    response = client.get("/test")

    csp = response.headers["Content-Security-Policy"]
    # In dev mode, unsafe-inline should be present for FastAPI Swagger UI
    assert "style-src 'self' 'unsafe-inline'" in csp


def test_hsts_not_added_for_http(client):
    """Test HSTS header is NOT added for HTTP requests."""
    response = client.get("/test")

    # HTTP request should not have HSTS header
    assert "Strict-Transport-Security" not in response.headers


def test_hsts_added_for_https(app):
    """Test HSTS header IS added for HTTPS requests."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
    )

    # Create client that simulates HTTPS
    client = TestClient(app, base_url="https://testserver")

    response = client.get("/test")

    # HTTPS request should have HSTS header
    assert "Strict-Transport-Security" in response.headers
    assert response.headers["Strict-Transport-Security"] == (
        "max-age=31536000; includeSubDomains"
    )


def test_hsts_with_custom_max_age(app):
    """Test HSTS header uses custom max-age."""
    custom_max_age = 3600  # 1 hour

    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=custom_max_age,
        csp_enabled=True,
    )

    client = TestClient(app, base_url="https://testserver")
    response = client.get("/test")

    assert "Strict-Transport-Security" in response.headers
    assert f"max-age={custom_max_age}" in response.headers["Strict-Transport-Security"]


def test_hsts_disabled(app):
    """Test HSTS header is not added when disabled."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=False,  # Disable HSTS
        hsts_max_age=31536000,
        csp_enabled=True,
    )

    client = TestClient(app, base_url="https://testserver")
    response = client.get("/test")

    # HSTS should not be present even on HTTPS when disabled
    assert "Strict-Transport-Security" not in response.headers


def test_csp_disabled(app):
    """Test CSP header is not added when disabled."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=False,  # Disable CSP
    )

    client = TestClient(app)
    response = client.get("/test")

    # CSP should not be present when disabled
    assert "Content-Security-Policy" not in response.headers

    # Other headers should still be present
    assert "X-Frame-Options" in response.headers
    assert "X-Content-Type-Options" in response.headers


def test_middleware_disabled(app):
    """Test no headers are added when middleware is disabled."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=False,  # Disable entire middleware
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
    )

    client = TestClient(app)
    response = client.get("/test")

    # No security headers should be added
    assert "X-Frame-Options" not in response.headers
    assert "X-Content-Type-Options" not in response.headers
    assert "X-XSS-Protection" not in response.headers
    assert "Content-Security-Policy" not in response.headers
    assert "Referrer-Policy" not in response.headers
    assert "Permissions-Policy" not in response.headers
    assert "Strict-Transport-Security" not in response.headers


def test_headers_not_overridden(client):
    """Test middleware does not override existing headers."""
    response = client.get("/test-custom-header")

    # Custom header should be preserved, not overridden
    assert response.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_multiple_requests(client):
    """Test headers are consistently added across multiple requests."""
    for _ in range(3):
        response = client.get("/test")

        assert response.status_code == 200
        assert "X-Frame-Options" in response.headers
        assert "X-Content-Type-Options" in response.headers
        assert "X-XSS-Protection" in response.headers


def test_hsts_with_forwarded_proto(app):
    """Test HSTS header is added when X-Forwarded-Proto is https."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
    )

    client = TestClient(app)

    # Simulate reverse proxy with X-Forwarded-Proto header
    response = client.get("/test", headers={"X-Forwarded-Proto": "https"})

    # HSTS should be added when X-Forwarded-Proto is https
    assert "Strict-Transport-Security" in response.headers


def test_hsts_not_added_with_http_forwarded_proto(app):
    """Test HSTS header is NOT added when X-Forwarded-Proto is http."""
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=True,
        hsts_enabled=True,
        hsts_max_age=31536000,
        csp_enabled=True,
    )

    client = TestClient(app)

    # Simulate reverse proxy with X-Forwarded-Proto header set to http
    response = client.get("/test", headers={"X-Forwarded-Proto": "http"})

    # HSTS should not be added when X-Forwarded-Proto is http
    assert "Strict-Transport-Security" not in response.headers


def test_all_endpoints_get_headers(client):
    """Test headers are added to all endpoints."""
    # Test endpoint exists
    response = client.get("/test")
    assert response.status_code == 200
    assert "X-Frame-Options" in response.headers

    # Even 404 responses should get security headers
    response = client.get("/nonexistent")
    assert response.status_code == 404
    assert "X-Frame-Options" in response.headers
    assert "X-Content-Type-Options" in response.headers

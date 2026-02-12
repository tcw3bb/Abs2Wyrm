"""
Unit tests for rate limiting middleware.

Tests rate limit enforcement, headers, and different limits for different endpoint types.
"""

import asyncio
import logging
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from src.middleware.rate_limit import (
    get_rate_limit_key,
    limiter,
    rate_limit_exceeded_handler,
    get_rate_limits,
)

logger = logging.getLogger(__name__)


class TestRateLimitKey:
    """Test rate limit key generation."""

    def test_get_rate_limit_key_with_user(self):
        """Test rate limit key uses user ID when available."""
        # Create mock request with user in state
        request = Mock(spec=Request)
        mock_user = Mock()
        mock_user.id = 123
        request.state.user = mock_user

        key = get_rate_limit_key(request)
        assert key == "user:123"

    def test_get_rate_limit_key_with_api_key(self):
        """Test rate limit key uses API key hash when no user."""
        # Create mock request with API key header
        request = Mock(spec=Request)
        request.state.user = None
        request.headers = {"X-API-Key": "test-api-key-12345"}

        key = get_rate_limit_key(request)
        assert key.startswith("apikey:")
        assert len(key) == 23  # "apikey:" (7) + 16 chars

    def test_get_rate_limit_key_with_ip(self):
        """Test rate limit key falls back to IP address."""
        # Create mock request without user or API key
        request = Mock(spec=Request)
        request.state.user = None
        request.headers = {}
        request.client = Mock()
        request.client.host = "192.168.1.100"

        with patch("src.middleware.rate_limit.get_remote_address") as mock_get_ip:
            mock_get_ip.return_value = "192.168.1.100"
            key = get_rate_limit_key(request)
            assert key == "192.168.1.100"

    def test_get_rate_limit_key_consistent_hashing(self):
        """Test API key hashing is consistent."""
        request1 = Mock(spec=Request)
        request1.state.user = None
        request1.headers = {"X-API-Key": "same-key"}

        request2 = Mock(spec=Request)
        request2.state.user = None
        request2.headers = {"X-API-Key": "same-key"}

        key1 = get_rate_limit_key(request1)
        key2 = get_rate_limit_key(request2)
        assert key1 == key2

    def test_get_rate_limit_key_different_keys(self):
        """Test different API keys produce different hashes."""
        request1 = Mock(spec=Request)
        request1.state.user = None
        request1.headers = {"X-API-Key": "key-1"}

        request2 = Mock(spec=Request)
        request2.state.user = None
        request2.headers = {"X-API-Key": "key-2"}

        key1 = get_rate_limit_key(request1)
        key2 = get_rate_limit_key(request2)
        assert key1 != key2


class TestRateLimitExceededHandler:
    """Test rate limit exceeded error handler."""

    def test_rate_limit_exceeded_handler_status(self):
        """Test handler returns 429 status code."""
        request = Mock(spec=Request)
        request.method = "GET"
        request.url = Mock()
        request.url.path = "/api/users"
        request.state.user = None
        request.headers = {}
        request.client = Mock()
        request.client.host = "127.0.0.1"

        exc = Mock(spec=RateLimitExceeded)
        exc.limit = 100
        exc.retry_after = 60
        exc.reset_time = 1234567890

        with patch("src.middleware.rate_limit.get_remote_address") as mock_get_ip:
            mock_get_ip.return_value = "127.0.0.1"
            response = rate_limit_exceeded_handler(request, exc)

        assert response.status_code == 429

    def test_rate_limit_exceeded_handler_content(self):
        """Test handler returns correct error content."""
        request = Mock(spec=Request)
        request.method = "POST"
        request.url = Mock()
        request.url.path = "/api/users/1/mappings"
        request.state.user = None
        request.headers = {}
        request.client = Mock()
        request.client.host = "127.0.0.1"

        exc = Mock(spec=RateLimitExceeded)
        exc.limit = 60
        exc.retry_after = 30
        exc.reset_time = 1234567890

        with patch("src.middleware.rate_limit.get_remote_address") as mock_get_ip:
            mock_get_ip.return_value = "127.0.0.1"
            response = rate_limit_exceeded_handler(request, exc)

        # Parse JSON body
        import json

        body = json.loads(response.body)
        assert body["error"] == "Rate limit exceeded"
        assert "retry_after" in body
        assert body["retry_after"] == 30

    def test_rate_limit_exceeded_handler_headers(self):
        """Test handler sets correct rate limit headers."""
        request = Mock(spec=Request)
        request.method = "GET"
        request.url = Mock()
        request.url.path = "/api/users"
        request.state.user = None
        request.headers = {}
        request.client = Mock()
        request.client.host = "127.0.0.1"

        exc = Mock(spec=RateLimitExceeded)
        exc.limit = 100
        exc.retry_after = 60
        exc.reset_time = 1234567890

        with patch("src.middleware.rate_limit.get_remote_address") as mock_get_ip:
            mock_get_ip.return_value = "127.0.0.1"
            response = rate_limit_exceeded_handler(request, exc)

        # Check headers (FastAPI lowercases header keys)
        headers = dict(response.headers)
        assert "retry-after" in headers
        assert headers["retry-after"] == "60"
        assert "x-ratelimit-limit" in headers
        assert headers["x-ratelimit-limit"] == "100"
        assert "x-ratelimit-remaining" in headers
        assert headers["x-ratelimit-remaining"] == "0"


class TestRateLimitConfiguration:
    """Test rate limit configuration."""

    @patch("src.config.get_settings")
    def test_get_rate_limits_default_values(self, mock_get_settings):
        """Test get_rate_limits returns default configuration."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.rate_limit_public = "200/minute"
        mock_settings.rate_limit_registration = "5/hour"
        mock_settings.rate_limit_auth_read = "100/minute"
        mock_settings.rate_limit_auth_write = "60/minute"
        mock_settings.rate_limit_admin = "30/minute"
        mock_get_settings.return_value = mock_settings

        limits = get_rate_limits()

        assert limits["public"] == "200/minute"
        assert limits["registration"] == "5/hour"
        assert limits["auth_read"] == "100/minute"
        assert limits["auth_write"] == "60/minute"
        assert limits["admin"] == "30/minute"

    @patch("src.config.get_settings")
    def test_get_rate_limits_custom_values(self, mock_get_settings):
        """Test get_rate_limits with custom configuration."""
        # Mock settings with custom values
        mock_settings = Mock()
        mock_settings.rate_limit_public = "500/minute"
        mock_settings.rate_limit_registration = "10/hour"
        mock_settings.rate_limit_auth_read = "200/minute"
        mock_settings.rate_limit_auth_write = "120/minute"
        mock_settings.rate_limit_admin = "60/minute"
        mock_get_settings.return_value = mock_settings

        limits = get_rate_limits()

        assert limits["public"] == "500/minute"
        assert limits["registration"] == "10/hour"
        assert limits["auth_read"] == "200/minute"
        assert limits["auth_write"] == "120/minute"
        assert limits["admin"] == "60/minute"


class TestLimiterInstance:
    """Test limiter instance configuration."""

    def test_limiter_instance_exists(self):
        """Test limiter instance is created."""
        assert limiter is not None
        assert isinstance(limiter, Limiter)

    def test_limiter_key_function(self):
        """Test limiter uses custom key function."""
        assert limiter._key_func == get_rate_limit_key

    def test_limiter_headers_enabled(self):
        """Test limiter has headers enabled."""
        assert limiter._headers_enabled is True

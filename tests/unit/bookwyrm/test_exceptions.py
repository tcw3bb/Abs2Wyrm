"""Tests for BookWyrm exceptions."""

import pytest

from src.bookwyrm.exceptions import (
    AuthenticationError,
    BookWyrmError,
    CSRFError,
    RateLimitError,
    SessionExpiredError,
)


class TestBookWyrmError:
    """Test base BookWyrmError exception."""

    def test_base_exception(self):
        """Test raising base BookWyrmError."""
        with pytest.raises(BookWyrmError):
            raise BookWyrmError("Test error")

    def test_base_exception_message(self):
        """Test exception message."""
        error = BookWyrmError("Test error message")
        assert str(error) == "Test error message"


class TestAuthenticationError:
    """Test AuthenticationError exception."""

    def test_authentication_error(self):
        """Test raising AuthenticationError."""
        with pytest.raises(AuthenticationError):
            raise AuthenticationError("Login failed")

    def test_authentication_error_inherits_base(self):
        """Test that AuthenticationError inherits from BookWyrmError."""
        with pytest.raises(BookWyrmError):
            raise AuthenticationError("Login failed")


class TestSessionExpiredError:
    """Test SessionExpiredError exception."""

    def test_session_expired_error(self):
        """Test raising SessionExpiredError."""
        with pytest.raises(SessionExpiredError):
            raise SessionExpiredError("Session expired")

    def test_session_expired_error_inherits_base(self):
        """Test that SessionExpiredError inherits from BookWyrmError."""
        with pytest.raises(BookWyrmError):
            raise SessionExpiredError("Session expired")


class TestCSRFError:
    """Test CSRFError exception."""

    def test_csrf_error(self):
        """Test raising CSRFError."""
        with pytest.raises(CSRFError):
            raise CSRFError("CSRF token missing")

    def test_csrf_error_inherits_base(self):
        """Test that CSRFError inherits from BookWyrmError."""
        with pytest.raises(BookWyrmError):
            raise CSRFError("CSRF token missing")


class TestRateLimitError:
    """Test RateLimitError exception."""

    def test_rate_limit_error(self):
        """Test raising RateLimitError."""
        with pytest.raises(RateLimitError):
            raise RateLimitError("Rate limit exceeded")

    def test_rate_limit_error_with_retry_after(self):
        """Test RateLimitError with retry_after attribute."""
        error = RateLimitError("Rate limit exceeded", retry_after=120)
        assert error.retry_after == 120

    def test_rate_limit_error_default_retry_after(self):
        """Test RateLimitError with default retry_after."""
        error = RateLimitError("Rate limit exceeded")
        assert error.retry_after == 60

    def test_rate_limit_error_inherits_base(self):
        """Test that RateLimitError inherits from BookWyrmError."""
        with pytest.raises(BookWyrmError):
            raise RateLimitError("Rate limit exceeded")

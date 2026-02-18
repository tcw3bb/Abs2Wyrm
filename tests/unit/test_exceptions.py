"""
Unit tests for exception classes.

Tests all custom exception classes from audiobookshelf and bookwyrm modules,
verifying inheritance, message preservation, and proper exception handling.
"""

import pytest

from src.audiobookshelf.exceptions import (
    AudiobookshelfError,
    WebSocketError,
)
from src.audiobookshelf.exceptions import AuthenticationError as ABSAuthenticationError
from src.audiobookshelf.exceptions import RateLimitError as ABSRateLimitError
from src.bookwyrm.exceptions import AuthenticationError as BWAuthenticationError
from src.bookwyrm.exceptions import (
    BookWyrmError,
    CSRFError,
    SessionExpiredError,
)
from src.bookwyrm.exceptions import RateLimitError as BWRateLimitError


class TestAudiobookshelfExceptions:
    """Test Audiobookshelf exception classes."""

    def test_audiobookshelf_error_can_be_raised(self) -> None:
        """Test AudiobookshelfError can be raised and caught."""
        with pytest.raises(AudiobookshelfError) as exc_info:
            raise AudiobookshelfError("Test error")

        assert str(exc_info.value) == "Test error"

    def test_audiobookshelf_error_inherits_from_exception(self) -> None:
        """Test AudiobookshelfError inherits from Exception."""
        error = AudiobookshelfError("Test")
        assert isinstance(error, Exception)

    def test_authentication_error_can_be_raised(self) -> None:
        """Test AuthenticationError can be raised and caught."""
        with pytest.raises(ABSAuthenticationError) as exc_info:
            raise ABSAuthenticationError("Invalid credentials")

        assert str(exc_info.value) == "Invalid credentials"

    def test_authentication_error_inherits_from_base(self) -> None:
        """Test AuthenticationError inherits from AudiobookshelfError."""
        error = ABSAuthenticationError("Test")
        assert isinstance(error, AudiobookshelfError)
        assert isinstance(error, Exception)

    def test_authentication_error_caught_by_base_class(self) -> None:
        """Test AuthenticationError can be caught by base class."""
        try:
            raise ABSAuthenticationError("Login failed")
        except AudiobookshelfError as e:
            caught_error = e

        assert isinstance(caught_error, ABSAuthenticationError)
        assert str(caught_error) == "Login failed"

    def test_websocket_error_can_be_raised(self) -> None:
        """Test WebSocketError can be raised and caught."""
        with pytest.raises(WebSocketError) as exc_info:
            raise WebSocketError("Connection failed")

        assert str(exc_info.value) == "Connection failed"

    def test_websocket_error_inherits_from_base(self) -> None:
        """Test WebSocketError inherits from AudiobookshelfError."""
        error = WebSocketError("Test")
        assert isinstance(error, AudiobookshelfError)
        assert isinstance(error, Exception)

    def test_websocket_error_caught_by_base_class(self) -> None:
        """Test WebSocketError can be caught by base class."""
        try:
            raise WebSocketError("WS disconnect")
        except AudiobookshelfError as e:
            caught_error = e

        assert isinstance(caught_error, WebSocketError)
        assert str(caught_error) == "WS disconnect"

    def test_rate_limit_error_can_be_raised(self) -> None:
        """Test RateLimitError can be raised and caught."""
        with pytest.raises(ABSRateLimitError) as exc_info:
            raise ABSRateLimitError("Too many requests")

        assert str(exc_info.value) == "Too many requests"

    def test_rate_limit_error_inherits_from_base(self) -> None:
        """Test RateLimitError inherits from AudiobookshelfError."""
        error = ABSRateLimitError("Test")
        assert isinstance(error, AudiobookshelfError)
        assert isinstance(error, Exception)

    def test_rate_limit_error_caught_by_base_class(self) -> None:
        """Test RateLimitError can be caught by base class."""
        try:
            raise ABSRateLimitError("Rate limited")
        except AudiobookshelfError as e:
            caught_error = e

        assert isinstance(caught_error, ABSRateLimitError)
        assert str(caught_error) == "Rate limited"

    def test_exception_message_preserved_through_inheritance(self) -> None:
        """Test exception messages are preserved through inheritance chain."""
        message = "Detailed error message with context"

        with pytest.raises(ABSAuthenticationError) as exc_info:
            raise ABSAuthenticationError(message)

        assert str(exc_info.value) == message

    def test_multiple_exception_types_distinguishable(self) -> None:
        """Test different exception types can be distinguished."""
        auth_error = ABSAuthenticationError("Auth failed")
        ws_error = WebSocketError("WS failed")
        rate_error = ABSRateLimitError("Rate limited")

        assert type(auth_error) is not type(ws_error)
        assert type(auth_error) is not type(rate_error)
        assert type(ws_error) is not type(rate_error)


class TestBookWyrmExceptions:
    """Test BookWyrm exception classes."""

    def test_bookwyrm_error_can_be_raised(self) -> None:
        """Test BookWyrmError can be raised and caught."""
        with pytest.raises(BookWyrmError) as exc_info:
            raise BookWyrmError("Test error")

        assert str(exc_info.value) == "Test error"

    def test_bookwyrm_error_inherits_from_exception(self) -> None:
        """Test BookWyrmError inherits from Exception."""
        error = BookWyrmError("Test")
        assert isinstance(error, Exception)

    def test_authentication_error_can_be_raised(self) -> None:
        """Test AuthenticationError can be raised and caught."""
        with pytest.raises(BWAuthenticationError) as exc_info:
            raise BWAuthenticationError("Login failed")

        assert str(exc_info.value) == "Login failed"

    def test_authentication_error_inherits_from_base(self) -> None:
        """Test AuthenticationError inherits from BookWyrmError."""
        error = BWAuthenticationError("Test")
        assert isinstance(error, BookWyrmError)
        assert isinstance(error, Exception)

    def test_authentication_error_caught_by_base_class(self) -> None:
        """Test AuthenticationError can be caught by base class."""
        try:
            raise BWAuthenticationError("Invalid password")
        except BookWyrmError as e:
            caught_error = e

        assert isinstance(caught_error, BWAuthenticationError)
        assert str(caught_error) == "Invalid password"

    def test_session_expired_error_can_be_raised(self) -> None:
        """Test SessionExpiredError can be raised and caught."""
        with pytest.raises(SessionExpiredError) as exc_info:
            raise SessionExpiredError("Session expired")

        assert str(exc_info.value) == "Session expired"

    def test_session_expired_error_inherits_from_base(self) -> None:
        """Test SessionExpiredError inherits from BookWyrmError."""
        error = SessionExpiredError("Test")
        assert isinstance(error, BookWyrmError)
        assert isinstance(error, Exception)

    def test_session_expired_error_caught_by_base_class(self) -> None:
        """Test SessionExpiredError can be caught by base class."""
        try:
            raise SessionExpiredError("Session timeout")
        except BookWyrmError as e:
            caught_error = e

        assert isinstance(caught_error, SessionExpiredError)
        assert str(caught_error) == "Session timeout"

    def test_csrf_error_can_be_raised(self) -> None:
        """Test CSRFError can be raised and caught."""
        with pytest.raises(CSRFError) as exc_info:
            raise CSRFError("CSRF token missing")

        assert str(exc_info.value) == "CSRF token missing"

    def test_csrf_error_inherits_from_base(self) -> None:
        """Test CSRFError inherits from BookWyrmError."""
        error = CSRFError("Test")
        assert isinstance(error, BookWyrmError)
        assert isinstance(error, Exception)

    def test_csrf_error_caught_by_base_class(self) -> None:
        """Test CSRFError can be caught by base class."""
        try:
            raise CSRFError("Invalid CSRF token")
        except BookWyrmError as e:
            caught_error = e

        assert isinstance(caught_error, CSRFError)
        assert str(caught_error) == "Invalid CSRF token"

    def test_rate_limit_error_can_be_raised(self) -> None:
        """Test RateLimitError can be raised and caught."""
        with pytest.raises(BWRateLimitError) as exc_info:
            raise BWRateLimitError("Too many requests")

        assert str(exc_info.value) == "Too many requests"

    def test_rate_limit_error_with_retry_after(self) -> None:
        """Test RateLimitError stores retry_after parameter."""
        error = BWRateLimitError("Rate limited", retry_after=120)

        assert str(error) == "Rate limited"
        assert error.retry_after == 120

    def test_rate_limit_error_default_retry_after(self) -> None:
        """Test RateLimitError has default retry_after value."""
        error = BWRateLimitError("Rate limited")

        assert error.retry_after == 60

    def test_rate_limit_error_inherits_from_base(self) -> None:
        """Test RateLimitError inherits from BookWyrmError."""
        error = BWRateLimitError("Test")
        assert isinstance(error, BookWyrmError)
        assert isinstance(error, Exception)

    def test_rate_limit_error_caught_by_base_class(self) -> None:
        """Test RateLimitError can be caught by base class."""
        try:
            raise BWRateLimitError("Rate exceeded", retry_after=90)
        except BookWyrmError as e:
            caught_error = e

        assert isinstance(caught_error, BWRateLimitError)
        assert str(caught_error) == "Rate exceeded"
        assert caught_error.retry_after == 90

    def test_exception_message_preserved_through_inheritance(self) -> None:
        """Test exception messages are preserved through inheritance chain."""
        message = "Detailed error message with context"

        with pytest.raises(BWAuthenticationError) as exc_info:
            raise BWAuthenticationError(message)

        assert str(exc_info.value) == message

    def test_multiple_exception_types_distinguishable(self) -> None:
        """Test different exception types can be distinguished."""
        auth_error = BWAuthenticationError("Auth failed")
        session_error = SessionExpiredError("Session expired")
        csrf_error = CSRFError("CSRF invalid")
        rate_error = BWRateLimitError("Rate limited")

        assert type(auth_error) is not type(session_error)
        assert type(auth_error) is not type(csrf_error)
        assert type(auth_error) is not type(rate_error)
        assert type(session_error) is not type(csrf_error)
        assert type(session_error) is not type(rate_error)
        assert type(csrf_error) is not type(rate_error)


class TestCrossModuleExceptions:
    """Test exception handling across modules."""

    def test_abs_and_bw_exceptions_are_independent(self) -> None:
        """Test Audiobookshelf and BookWyrm exceptions are independent."""
        abs_error = AudiobookshelfError("ABS error")
        bw_error = BookWyrmError("BW error")

        # They should not be instances of each other's base classes
        assert not isinstance(abs_error, BookWyrmError)
        assert not isinstance(bw_error, AudiobookshelfError)

        # But both should be Exception instances
        assert isinstance(abs_error, Exception)
        assert isinstance(bw_error, Exception)

    def test_auth_errors_from_different_modules_distinguishable(self) -> None:
        """Test authentication errors from different modules are distinct."""
        abs_auth_error = ABSAuthenticationError("ABS auth failed")
        bw_auth_error = BWAuthenticationError("BW auth failed")

        assert type(abs_auth_error) is not type(bw_auth_error)
        assert not isinstance(abs_auth_error, BWAuthenticationError)
        assert not isinstance(bw_auth_error, ABSAuthenticationError)

    def test_rate_limit_errors_from_different_modules(self) -> None:
        """Test rate limit errors from different modules are distinct."""
        abs_rate_error = ABSRateLimitError("ABS rate limited")
        bw_rate_error = BWRateLimitError("BW rate limited")

        assert type(abs_rate_error) is not type(bw_rate_error)

        # Only BookWyrm rate limit error has retry_after attribute
        assert hasattr(bw_rate_error, "retry_after")
        assert not hasattr(abs_rate_error, "retry_after")

    def test_catching_specific_exceptions_across_modules(self) -> None:
        """Test catching specific exception types across modules."""
        # Should be able to catch specific exceptions without catching others
        with pytest.raises(ABSAuthenticationError):
            raise ABSAuthenticationError("ABS auth failed")

        with pytest.raises(BWAuthenticationError):
            raise BWAuthenticationError("BW auth failed")

        # Catching one shouldn't catch the other
        try:
            raise ABSAuthenticationError("ABS error")
        except BWAuthenticationError:
            pytest.fail("Should not catch BookWyrm error")
        except ABSAuthenticationError:
            pass  # Expected

    def test_empty_error_messages(self) -> None:
        """Test exceptions with empty messages."""
        abs_error = AudiobookshelfError("")
        bw_error = BookWyrmError("")

        assert str(abs_error) == ""
        assert str(bw_error) == ""

    def test_none_error_messages(self) -> None:
        """Test exceptions handle None messages gracefully."""
        # Exceptions convert None to string "None"
        abs_error = AudiobookshelfError(None)
        bw_error = BookWyrmError(None)

        assert str(abs_error) == "None"
        assert str(bw_error) == "None"

    def test_special_characters_in_messages(self) -> None:
        """Test exceptions with special characters in messages."""
        message = "Error: 'test' failed with <special> & \"quoted\" chars\n\ttab"

        abs_error = AudiobookshelfError(message)
        bw_error = BookWyrmError(message)

        assert str(abs_error) == message
        assert str(bw_error) == message

    def test_unicode_in_messages(self) -> None:
        """Test exceptions with unicode characters."""
        message = "Error: 测试 🔥 ñoño"

        abs_error = AudiobookshelfError(message)
        bw_error = BookWyrmError(message)

        assert str(abs_error) == message
        assert str(bw_error) == message

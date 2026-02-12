"""
Unit tests for BookWyrm session manager.

Tests authentication, CSRF handling, session persistence,
and automatic re-authentication using mocked HTTP responses.
"""

from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest

from src.bookwyrm.exceptions import (
    AuthenticationError,
    CSRFError,
    SessionExpiredError,
)
from src.bookwyrm.session import BookWyrmSession


class TestBookWyrmSessionLogin:
    """Tests for BookWyrm login functionality."""

    @pytest.mark.asyncio
    async def test_should_login_successfully_with_valid_credentials(self) -> None:
        """Test successful login with valid credentials."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock HTTP responses
        mock_get_response = AsyncMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(
            return_value="""<html>
            <form><input name="csrfmiddlewaretoken" value="test-csrf-token" /></form>
            </html>"""
        )
        mock_get_response.raise_for_status = MagicMock()

        mock_post_response = AsyncMock()
        mock_post_response.status = 302
        mock_post_response.raise_for_status = MagicMock()

        # Act
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                return_value=AsyncMock(
                    __aenter__=AsyncMock(return_value=mock_get_response)
                ),
            ):
                with patch.object(
                    session_manager._session,
                    "post",
                    return_value=AsyncMock(
                        __aenter__=AsyncMock(return_value=mock_post_response)
                    ),
                ):
                    # Mock cookie extraction
                    with patch.object(
                        session_manager,
                        "_extract_csrf_from_cookies",
                        return_value="test-csrf-token",
                    ):
                        with patch.object(
                            session_manager,
                            "_get_session_cookie",
                            return_value="test-session-id",
                        ):
                            csrf_token = await session_manager.login()

                            # Assert
                            assert csrf_token == "test-csrf-token"
                            assert session_manager.get_csrf_token() == "test-csrf-token"

    @pytest.mark.asyncio
    async def test_should_fail_login_with_invalid_credentials(self) -> None:
        """Test login failure with invalid credentials."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="wronguser",
            password="wrongpass",
        )

        # Mock HTTP responses
        mock_get_response = AsyncMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(
            return_value="""<html>
            <form><input name="csrfmiddlewaretoken" value="test-csrf-token" /></form>
            </html>"""
        )
        mock_get_response.raise_for_status = MagicMock()

        mock_post_response = AsyncMock()
        mock_post_response.status = 200  # No redirect = failed login
        mock_post_response.raise_for_status = MagicMock()

        # Act & Assert
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                return_value=AsyncMock(
                    __aenter__=AsyncMock(return_value=mock_get_response)
                ),
            ):
                with patch.object(
                    session_manager._session,
                    "post",
                    return_value=AsyncMock(
                        __aenter__=AsyncMock(return_value=mock_post_response)
                    ),
                ):
                    with patch.object(
                        session_manager,
                        "_extract_csrf_from_cookies",
                        return_value="test-csrf-token",
                    ):
                        with patch.object(
                            session_manager,
                            "_get_session_cookie",
                            return_value=None,  # No session cookie = failed login
                        ):
                            with pytest.raises(AuthenticationError) as exc_info:
                                await session_manager.login()

                            assert "No session cookie received" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_extract_csrf_token_from_cookies(self) -> None:
        """Test CSRF token extraction from cookies (preferred method)."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            # Create a mock cookie
            mock_cookie = MagicMock()
            mock_cookie.key = "csrftoken"
            mock_cookie.value = "extracted-csrf-token"

            # Use PropertyMock to properly patch the cookie_jar property
            with patch.object(
                type(session_manager._session),
                "cookie_jar",
                new_callable=PropertyMock,
                return_value=[mock_cookie],
            ):
                csrf_token = session_manager._extract_csrf_from_cookies()

                # Assert
                assert csrf_token == "extracted-csrf-token"

    @pytest.mark.asyncio
    async def test_should_extract_csrf_token_from_html_fallback(self) -> None:
        """Test CSRF token extraction from HTML when not in cookies."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        html = """
        <html>
            <form method="POST">
                <input type="hidden" name="csrfmiddlewaretoken" value="html-csrf-token" />
            </form>
        </html>
        """

        # Act
        csrf_token = session_manager._extract_csrf_from_html(html)

        # Assert
        assert csrf_token == "html-csrf-token"

    @pytest.mark.asyncio
    async def test_should_raise_error_when_no_csrf_token_found(self) -> None:
        """Test error when CSRF token cannot be extracted."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock HTTP response with no CSRF token
        mock_get_response = AsyncMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(return_value="<html><form></form></html>")
        mock_get_response.raise_for_status = MagicMock()

        # Act & Assert
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                return_value=AsyncMock(
                    __aenter__=AsyncMock(return_value=mock_get_response)
                ),
            ):
                # Use PropertyMock to properly patch the cookie_jar property
                with patch.object(
                    type(session_manager._session),
                    "cookie_jar",
                    new_callable=PropertyMock,
                    return_value=[],
                ):
                    # Expect AuthenticationError (wraps CSRFError)
                    with pytest.raises(AuthenticationError) as exc_info:
                        await session_manager.login()

                    assert "Failed to extract CSRF token" in str(exc_info.value)


class TestBookWyrmSessionAuthentication:
    """Tests for session authentication checking."""

    @pytest.mark.asyncio
    async def test_should_detect_valid_session(self) -> None:
        """Test detection of valid authenticated session."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock successful response (not redirected to /login)
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.url = "https://bookwyrm.example.com/"

        # Act
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                return_value=AsyncMock(
                    __aenter__=AsyncMock(return_value=mock_response)
                ),
            ):
                with patch.object(
                    session_manager,
                    "_get_session_cookie",
                    return_value="valid-session-id",
                ):
                    is_authenticated = await session_manager.is_authenticated()

                    # Assert
                    assert is_authenticated is True

    @pytest.mark.asyncio
    async def test_should_detect_expired_session(self) -> None:
        """Test detection of expired session (redirect to login)."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock response that redirects to /login
        mock_response = AsyncMock()
        mock_response.status = 302
        mock_response.url = "https://bookwyrm.example.com/login"

        # Act
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                return_value=AsyncMock(
                    __aenter__=AsyncMock(return_value=mock_response)
                ),
            ):
                with patch.object(
                    session_manager,
                    "_get_session_cookie",
                    return_value="expired-session-id",
                ):
                    is_authenticated = await session_manager.is_authenticated()

                    # Assert
                    assert is_authenticated is False

    @pytest.mark.asyncio
    async def test_should_detect_missing_session_cookie(self) -> None:
        """Test detection when session cookie is missing."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            with patch.object(
                session_manager,
                "_get_session_cookie",
                return_value=None,
            ):
                is_authenticated = await session_manager.is_authenticated()

                # Assert
                assert is_authenticated is False

    @pytest.mark.asyncio
    async def test_should_refresh_session_when_expired(self) -> None:
        """Test automatic re-login when session expires."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            # Mock expired session
            with patch.object(
                session_manager,
                "is_authenticated",
                return_value=False,
            ):
                # Mock successful re-login
                with patch.object(
                    session_manager,
                    "login",
                    return_value="new-csrf-token",
                ) as mock_login:
                    await session_manager.refresh_if_needed()

                    # Assert - login should have been called
                    mock_login.assert_called_once()


class TestBookWyrmSessionPersistence:
    """Tests for session persistence and restoration."""

    @pytest.mark.asyncio
    async def test_should_encrypt_session_cookie_for_storage(self, valid_env) -> None:
        """Test encryption of session cookie for database storage."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            # Create mock cookies
            mock_cookie1 = MagicMock()
            mock_cookie1.key = "sessionid"
            mock_cookie1.value = "test-session-123"

            mock_cookie2 = MagicMock()
            mock_cookie2.key = "csrftoken"
            mock_cookie2.value = "test-csrf-456"

            # Use PropertyMock to properly patch the cookie_jar property
            with patch.object(
                type(session_manager._session),
                "cookie_jar",
                new_callable=PropertyMock,
                return_value=[mock_cookie1, mock_cookie2],
            ):
                encrypted_session = await session_manager.get_encrypted_session()

                # Assert
                assert encrypted_session is not None
                assert isinstance(encrypted_session, bytes)
                assert len(encrypted_session) > 0

    @pytest.mark.asyncio
    async def test_should_raise_error_when_encrypting_without_session(self) -> None:
        """Test error when trying to encrypt non-existent session."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act & Assert
        async with session_manager:
            with patch.object(
                session_manager,
                "_get_session_cookie",
                return_value=None,
            ):
                with pytest.raises(SessionExpiredError) as exc_info:
                    await session_manager.get_encrypted_session()

                assert "No session cookie to encrypt" in str(exc_info.value)


class TestBookWyrmSessionContextManager:
    """Tests for async context manager functionality."""

    @pytest.mark.asyncio
    async def test_should_initialize_session_on_enter(self) -> None:
        """Test that session is initialized when entering context."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            # Assert - session should be initialized
            assert session_manager._session is not None

    @pytest.mark.asyncio
    async def test_should_close_session_on_exit(self) -> None:
        """Test that session is closed when exiting context."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act
        async with session_manager:
            pass  # Just enter and exit

        # Assert - session should be closed
        assert session_manager._session is None

    @pytest.mark.asyncio
    async def test_should_handle_exceptions_in_context(self) -> None:
        """Test that session is properly closed even when exception occurs."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Act & Assert
        try:
            async with session_manager:
                raise ValueError("Test exception")
        except ValueError:
            pass

        # Session should still be closed
        assert session_manager._session is None


class TestBookWyrmSessionErrorHandling:
    """Tests for error handling scenarios."""

    @pytest.mark.asyncio
    async def test_should_handle_network_error_during_login(self) -> None:
        """Test handling of network errors during login."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock network error
        async def raise_network_error(*args, **kwargs):
            raise Exception("Network error")

        # Act & Assert
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                side_effect=raise_network_error,
            ):
                with pytest.raises(AuthenticationError) as exc_info:
                    await session_manager.login()

                assert "Login failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_handle_http_error_during_authentication_check(self) -> None:
        """Test handling of HTTP errors when checking authentication."""
        # Arrange
        session_manager = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass123",
        )

        # Mock HTTP error
        async def raise_http_error(*args, **kwargs):
            raise Exception("Server error")

        # Act
        async with session_manager:
            with patch.object(
                session_manager._session,
                "get",
                side_effect=raise_http_error,
            ):
                with patch.object(
                    session_manager,
                    "_get_session_cookie",
                    return_value="test-session",
                ):
                    is_authenticated = await session_manager.is_authenticated()

                    # Assert - should return False on error
                    assert is_authenticated is False

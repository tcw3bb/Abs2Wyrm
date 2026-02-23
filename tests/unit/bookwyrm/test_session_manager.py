"""
Tests for BookWyrm session manager.

Tests login, CSRF token handling, session persistence, and auto-refresh.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from src.bookwyrm.exceptions import AuthenticationError
from src.bookwyrm.session import BookWyrmSession
from src.database.encryption import encrypt_password, encrypt_session
from src.database.models import User


@pytest.fixture
async def db_user(db_session, valid_env):
    """Create a test user in the database."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("abs_pass"),
        bookwyrm_username="bookwyrm_user",
        bookwyrm_password=encrypt_password("bookwyrm_pass"),
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def session_manager(db_user, db_session):
    """Create BookWyrmSession instance for testing."""
    manager = BookWyrmSession(
        base_url="https://bookwyrm.example.com",
        username=db_user.bookwyrm_username,
        password=db_user.bookwyrm_password,
        user_id=db_user.id,
        db_session=db_session,
    )
    yield manager
    await manager.close()


class TestBookWyrmSessionInit:
    """Test session initialization."""

    @pytest.mark.asyncio
    async def test_init_parameters(self, db_user, db_session):
        """Test session manager initialization."""
        manager = BookWyrmSession(
            base_url="https://bookwyrm.example.com",
            username="testuser",
            password=db_user.bookwyrm_password,
            user_id=db_user.id,
            db_session=db_session,
        )

        assert manager.base_url == "https://bookwyrm.example.com"
        assert manager.username == "testuser"
        assert manager.user_id == db_user.id
        assert manager._session is None
        assert manager._authenticated is False

        await manager.close()

    @pytest.mark.asyncio
    async def test_base_url_trailing_slash_removed(self, db_user, db_session):
        """Test that trailing slash is removed from base URL."""
        manager = BookWyrmSession(
            base_url="https://bookwyrm.example.com/",
            username="testuser",
            password=db_user.bookwyrm_password,
            user_id=db_user.id,
            db_session=db_session,
        )

        assert manager.base_url == "https://bookwyrm.example.com"
        await manager.close()


class TestCSRFToken:
    """Test CSRF token extraction."""

    @pytest.mark.asyncio
    async def test_get_csrf_token_success(self, session_manager):
        """Test successful CSRF token extraction."""
        await session_manager._initialize_session()

        # Mock cookie jar with CSRF token
        mock_cookie = MagicMock()
        mock_cookie.key = "csrftoken"
        mock_cookie.value = "test-csrf-token"

        # Patch the cookie iteration directly
        with patch.object(
            type(session_manager._session.cookie_jar),
            "__iter__",
            return_value=iter([mock_cookie]),
        ):
            token = session_manager._extract_csrf_from_cookies()
            assert token == "test-csrf-token"

    @pytest.mark.asyncio
    async def test_get_csrf_token_not_found(self, session_manager):
        """Test CSRF token extraction when not present."""
        await session_manager._initialize_session()

        # Empty cookie jar
        with patch.object(
            session_manager._session.cookie_jar, "__iter__", return_value=iter([])
        ):
            token = session_manager.get_csrf_token()
            assert token is None

    @pytest.mark.asyncio
    async def test_get_csrf_token_no_session(self, session_manager):
        """Test CSRF token extraction with no session."""
        token = session_manager.get_csrf_token()
        assert token is None


class TestLogin:
    """Test login functionality."""

    @pytest.mark.asyncio
    async def test_login_success(self, session_manager, db_session):
        """Test successful login flow."""
        await session_manager._initialize_session()

        # Mock CSRF token and session cookie
        mock_csrf_cookie = MagicMock()
        mock_csrf_cookie.key = "csrftoken"
        mock_csrf_cookie.value = "test-csrf-token"

        mock_session_cookie = MagicMock()
        mock_session_cookie.key = "sessionid"
        mock_session_cookie.value = "test-session-id"

        # Mock responses as async context managers
        mock_get_response = MagicMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(return_value="<html></html>")
        mock_get_response.raise_for_status = MagicMock()
        mock_get_response.__aenter__ = AsyncMock(return_value=mock_get_response)
        mock_get_response.__aexit__ = AsyncMock(return_value=None)

        mock_post_response = MagicMock()
        mock_post_response.status = 302  # Django redirect on success
        mock_post_response.__aenter__ = AsyncMock(return_value=mock_post_response)
        mock_post_response.__aexit__ = AsyncMock(return_value=None)

        with (
            patch(
                "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
                AsyncMock(return_value=True),
            ),
            patch.object(
                session_manager._session, "get", return_value=mock_get_response
            ),
            patch.object(
                session_manager._session, "post", return_value=mock_post_response
            ),
            patch.object(
                type(session_manager._session.cookie_jar),
                "__iter__",
                side_effect=lambda: iter([mock_csrf_cookie, mock_session_cookie]),
            ),
        ):
            await session_manager.login()

            assert session_manager._authenticated is True

    @pytest.mark.asyncio
    async def test_login_no_csrf_token(self, session_manager):
        """Test login failure when CSRF token is missing."""
        await session_manager._initialize_session()

        mock_get_response = MagicMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(return_value="<html></html>")
        mock_get_response.raise_for_status = MagicMock()
        mock_get_response.__aenter__ = AsyncMock(return_value=mock_get_response)
        mock_get_response.__aexit__ = AsyncMock(return_value=None)

        with (
            patch(
                "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
                AsyncMock(return_value=True),
            ),
            patch.object(
                session_manager._session, "get", return_value=mock_get_response
            ),
            patch.object(
                type(session_manager._session.cookie_jar),
                "__iter__",
                return_value=iter([]),
            ),
            pytest.raises(AuthenticationError, match="Failed to extract CSRF token"),
        ):
            await session_manager.login()

    @pytest.mark.asyncio
    async def test_login_invalid_credentials(self, session_manager):
        """Test login failure with invalid credentials."""
        await session_manager._initialize_session()

        mock_cookie = MagicMock()
        mock_cookie.key = "csrftoken"
        mock_cookie.value = "test-csrf-token"

        mock_get_response = MagicMock()
        mock_get_response.status = 200
        mock_get_response.text = AsyncMock(return_value="<html></html>")
        mock_get_response.raise_for_status = MagicMock()
        mock_get_response.__aenter__ = AsyncMock(return_value=mock_get_response)
        mock_get_response.__aexit__ = AsyncMock(return_value=None)

        mock_post_response = MagicMock()
        mock_post_response.status = 401  # Unauthorized
        mock_post_response.text = AsyncMock(return_value="Login failed")
        mock_post_response.__aenter__ = AsyncMock(return_value=mock_post_response)
        mock_post_response.__aexit__ = AsyncMock(return_value=None)

        with (
            patch(
                "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
                AsyncMock(return_value=True),
            ),
            patch.object(
                session_manager._session, "get", return_value=mock_get_response
            ),
            patch.object(
                session_manager._session, "post", return_value=mock_post_response
            ),
            patch.object(
                type(session_manager._session.cookie_jar),
                "__iter__",
                return_value=iter([mock_cookie]),
            ),
            pytest.raises(AuthenticationError, match="Login failed with status 401"),
        ):
            await session_manager.login()

    @pytest.mark.asyncio
    async def test_login_get_page_fails(self, session_manager):
        """Test login failure when GET login page fails."""
        await session_manager._initialize_session()

        mock_get_response = MagicMock()
        mock_get_response.status = 500
        mock_get_response.raise_for_status = MagicMock(
            side_effect=Exception("500 Server Error")
        )
        mock_get_response.__aenter__ = AsyncMock(return_value=mock_get_response)
        mock_get_response.__aexit__ = AsyncMock(return_value=None)

        with (
            patch(
                "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
                AsyncMock(return_value=True),
            ),
            patch.object(
                session_manager._session, "get", return_value=mock_get_response
            ),
            pytest.raises(AuthenticationError, match="Login failed"),
        ):
            await session_manager.login()


class TestSessionPersistence:
    """Test session persistence to database."""

    @pytest.mark.asyncio
    async def test_save_session_to_db(self, session_manager, db_session, db_user):
        """Test saving session cookies to database."""
        await session_manager._initialize_session()

        # Mock cookies
        mock_cookie = MagicMock()
        mock_cookie.key = "sessionid"
        mock_cookie.value = "test-session-id"

        with patch.object(
            session_manager._session.cookie_jar,
            "__iter__",
            return_value=iter([mock_cookie]),
        ):
            await session_manager._save_session_to_db()

        # Verify saved to database
        stmt = select(User).where(User.id == db_user.id)
        result = await db_session.execute(stmt)
        user = result.scalar_one()

        assert user.bookwyrm_session is not None

    @pytest.mark.asyncio
    async def test_load_session_from_db(self, db_user, db_session):
        """Test loading session cookies from database."""
        # Save session to database
        session_data = json.dumps({"sessionid": "test-session-id"})
        encrypted = encrypt_session(session_data)

        stmt = select(User).where(User.id == db_user.id)
        result = await db_session.execute(stmt)
        user = result.scalar_one()
        user.bookwyrm_session = encrypted
        await db_session.commit()

        # Create new session manager
        manager = BookWyrmSession(
            base_url="https://bookwyrm.example.com",
            username=db_user.bookwyrm_username,
            password=db_user.bookwyrm_password,
            user_id=db_user.id,
            db_session=db_session,
        )

        await manager._initialize_session()

        # Should be authenticated after loading
        assert manager._authenticated is True

        await manager.close()

    @pytest.mark.asyncio
    async def test_load_session_no_stored_session(self, session_manager):
        """Test loading session when none is stored."""
        await session_manager._initialize_session()

        # Should not be authenticated (no session in database)
        # Note: The fixture creates a user without session data
        assert session_manager._authenticated is False


class TestAuthenticationCheck:
    """Test session authentication checking."""

    @pytest.mark.asyncio
    async def test_is_authenticated_valid_session(self, session_manager):
        """Test is_authenticated with valid session."""
        await session_manager._initialize_session()
        session_manager._authenticated = True

        mock_session_cookie = MagicMock()
        mock_session_cookie.key = "sessionid"
        mock_session_cookie.value = "test-session-id"

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.url = "https://bookwyrm.example.com/"
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=None)

        with (
            patch.object(
                type(session_manager._session.cookie_jar),
                "__iter__",
                return_value=iter([mock_session_cookie]),
            ),
            patch.object(session_manager._session, "get", return_value=mock_response),
        ):
            result = await session_manager.is_authenticated()
            assert result is True

    @pytest.mark.asyncio
    async def test_is_authenticated_expired_session(self, session_manager):
        """Test is_authenticated with expired session."""
        await session_manager._initialize_session()
        session_manager._authenticated = True

        mock_response = MagicMock()
        mock_response.status = 302  # Redirect to login
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=None)

        with patch.object(session_manager._session, "get", return_value=mock_response):
            result = await session_manager.is_authenticated()
            assert result is False
            assert session_manager._authenticated is False

    @pytest.mark.asyncio
    async def test_is_authenticated_no_session(self, session_manager):
        """Test is_authenticated with no session."""
        result = await session_manager.is_authenticated()
        assert result is False


class TestSessionValidation:
    """Test simplified session validation functionality."""

    @pytest.mark.asyncio
    async def test_ensure_session_with_valid_session(self, session_manager):
        """Test ensure_session does not re-login if session is valid."""
        await session_manager._initialize_session()

        # Mock is_session_valid to return True
        session_manager.is_session_valid = AsyncMock(return_value=True)
        session_manager.login = AsyncMock()

        await session_manager.ensure_session()

        # Should not call login
        session_manager.login.assert_not_called()

    @pytest.mark.asyncio
    async def test_ensure_session_with_expired_session(self, session_manager):
        """Test ensure_session re-authenticates if session is expired."""
        await session_manager._initialize_session()

        # Mock is_session_valid to return False
        session_manager.is_session_valid = AsyncMock(return_value=False)
        session_manager.login = AsyncMock()

        await session_manager.ensure_session()

        # Should call login
        session_manager.login.assert_called_once()


class TestEnsureAuthenticated:
    """Test ensure_authenticated method."""

    @pytest.mark.asyncio
    async def test_ensure_authenticated_already_valid(self, session_manager):
        """Test ensure_authenticated when already authenticated."""
        await session_manager._initialize_session()

        with patch.object(
            session_manager, "is_session_valid", AsyncMock(return_value=True)
        ):
            with patch.object(session_manager, "login", AsyncMock()) as login_mock:
                await session_manager.ensure_authenticated()
                login_mock.assert_not_called()

    @pytest.mark.asyncio
    async def test_ensure_authenticated_needs_refresh(self, session_manager):
        """Test ensure_authenticated when refresh is needed."""
        await session_manager._initialize_session()

        with patch.object(
            session_manager, "is_session_valid", AsyncMock(return_value=False)
        ):
            with patch.object(session_manager, "login", AsyncMock()) as login_mock:
                await session_manager.ensure_authenticated()
                login_mock.assert_awaited_once()


class TestContextManager:
    """Test async context manager functionality."""

    @pytest.mark.asyncio
    async def test_context_manager(self, db_user, db_session):
        """Test using BookWyrmSession as context manager."""
        async with BookWyrmSession(
            base_url="https://bookwyrm.example.com",
            username=db_user.bookwyrm_username,
            password=db_user.bookwyrm_password,
            user_id=db_user.id,
            db_session=db_session,
        ) as session:
            assert session._session is not None

        # Session should be closed after exit
        assert session._session is None

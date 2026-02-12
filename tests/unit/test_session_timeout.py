"""
Unit tests for session timeout functionality.

Tests session expiry detection, automatic refresh, and cleanup operations.
"""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.session_manager import BookWyrmSession
from src.database.models import User


@pytest.fixture
def mock_user():
    """Create a mock user with session fields."""
    user = MagicMock(spec=User)
    user.id = 1
    user.username = "testuser"
    user.bookwyrm_username = "testuser"
    user.bookwyrm_password = b"encrypted_password"
    user.bookwyrm_session = b"encrypted_session"
    user.is_active = True
    user.last_activity_at = datetime.utcnow()
    user.session_expires_at = datetime.utcnow() + timedelta(hours=24)
    return user


@pytest.fixture
def mock_db_session():
    """Create a mock database session."""
    session = AsyncMock(spec=AsyncSession)
    return session


@pytest.fixture
async def session_manager(mock_db_session):
    """Create a BookWyrmSession instance."""
    manager = BookWyrmSession(
        base_url="https://bookwyrm.example.com",
        username="testuser",
        password=b"encrypted_password",
        user_id=1,
        db_session=mock_db_session,
        session_timeout_hours=24,
    )
    return manager


@pytest.mark.asyncio
async def test_update_session_activity(session_manager, mock_db_session, mock_user):
    """Test updating session activity timestamp."""
    # Mock database query
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    await session_manager.update_session_activity()

    # Verify user timestamps were updated
    assert mock_user.last_activity_at is not None
    assert mock_user.session_expires_at is not None
    assert mock_user.session_expires_at > datetime.utcnow()
    mock_db_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_update_session_activity_calculates_correct_expiration(
    session_manager, mock_db_session, mock_user
):
    """Test that session expiration is calculated correctly."""
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    now = datetime.utcnow()
    await session_manager.update_session_activity()

    # Expiration should be approximately 24 hours from now
    expected_expiry = now + timedelta(hours=24)
    assert abs((mock_user.session_expires_at - expected_expiry).total_seconds()) < 5


@pytest.mark.asyncio
async def test_update_session_activity_handles_missing_user(
    session_manager, mock_db_session
):
    """Test handling when user not found in database."""
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = None
    mock_db_session.execute.return_value = result_mock

    # Should not raise exception
    await session_manager.update_session_activity()
    mock_db_session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_is_session_expired_valid_session(
    session_manager, mock_db_session, mock_user
):
    """Test session expiry check with valid session."""
    # Set expiration in the future
    mock_user.session_expires_at = datetime.utcnow() + timedelta(hours=12)

    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    is_expired = await session_manager.is_session_expired()
    assert is_expired is False


@pytest.mark.asyncio
async def test_is_session_expired_expired_session(
    session_manager, mock_db_session, mock_user
):
    """Test session expiry check with expired session."""
    # Set expiration in the past
    mock_user.session_expires_at = datetime.utcnow() - timedelta(hours=1)

    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    is_expired = await session_manager.is_session_expired()
    assert is_expired is True


@pytest.mark.asyncio
async def test_is_session_expired_no_expiration_set(
    session_manager, mock_db_session, mock_user
):
    """Test session expiry check when expiration time not set."""
    mock_user.session_expires_at = None

    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    is_expired = await session_manager.is_session_expired()
    assert is_expired is True


@pytest.mark.asyncio
async def test_is_session_expired_user_not_found(session_manager, mock_db_session):
    """Test session expiry check when user not found."""
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = None
    mock_db_session.execute.return_value = result_mock

    is_expired = await session_manager.is_session_expired()
    assert is_expired is True


@pytest.mark.asyncio
async def test_cleanup_expired_sessions():
    """Test cleanup of expired sessions."""
    mock_db_session = AsyncMock(spec=AsyncSession)

    # Create mock users with expired sessions
    user1 = MagicMock(spec=User)
    user1.username = "user1"
    user1.bookwyrm_session = b"session1"
    user1.session_expires_at = datetime.utcnow() - timedelta(hours=2)

    user2 = MagicMock(spec=User)
    user2.username = "user2"
    user2.bookwyrm_session = b"session2"
    user2.session_expires_at = datetime.utcnow() - timedelta(hours=1)

    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = [user1, user2]
    mock_db_session.execute.return_value = result_mock

    count = await BookWyrmSession.cleanup_expired_sessions(mock_db_session)

    # Verify cleanup
    assert count == 2
    assert user1.bookwyrm_session is None
    assert user1.session_expires_at is None
    assert user2.bookwyrm_session is None
    assert user2.session_expires_at is None
    mock_db_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_no_expired():
    """Test cleanup when no sessions are expired."""
    mock_db_session = AsyncMock(spec=AsyncSession)

    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = []
    mock_db_session.execute.return_value = result_mock

    count = await BookWyrmSession.cleanup_expired_sessions(mock_db_session)

    assert count == 0
    mock_db_session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_handles_errors():
    """Test error handling in cleanup operation."""
    mock_db_session = AsyncMock(spec=AsyncSession)
    mock_db_session.execute.side_effect = Exception("Database error")

    with pytest.raises(Exception, match="Database error"):
        await BookWyrmSession.cleanup_expired_sessions(mock_db_session)

    mock_db_session.rollback.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_authenticated_refreshes_expired_session(
    session_manager, mock_db_session, mock_user
):
    """Test that ensure_authenticated refreshes expired sessions."""
    # Setup expired session
    mock_user.session_expires_at = datetime.utcnow() - timedelta(hours=1)

    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    # Mock refresh_session
    session_manager.refresh_session = AsyncMock()

    await session_manager.ensure_authenticated()

    # Verify refresh was called
    session_manager.refresh_session.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_authenticated_updates_activity_on_valid_session(
    session_manager, mock_db_session, mock_user
):
    """Test that ensure_authenticated updates activity for valid sessions."""
    # Setup valid session
    mock_user.session_expires_at = datetime.utcnow() + timedelta(hours=12)

    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    # Mock is_authenticated to return True
    session_manager.is_authenticated = AsyncMock(return_value=True)
    session_manager._authenticated = True

    await session_manager.ensure_authenticated()

    # Verify activity was updated
    assert mock_user.last_activity_at is not None
    mock_db_session.commit.assert_called()


@pytest.mark.asyncio
async def test_configurable_timeout():
    """Test that session timeout is configurable."""
    mock_db_session = AsyncMock(spec=AsyncSession)

    # Create manager with custom timeout
    manager = BookWyrmSession(
        base_url="https://bookwyrm.example.com",
        username="testuser",
        password=b"encrypted_password",
        user_id=1,
        db_session=mock_db_session,
        session_timeout_hours=48,  # 2 days
    )

    assert manager.session_timeout_hours == 48

    # Mock user and database
    mock_user = MagicMock(spec=User)
    mock_user.id = 1
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    await manager.update_session_activity()

    # Verify expiration is 48 hours from now
    expected_expiry = datetime.utcnow() + timedelta(hours=48)
    assert abs((mock_user.session_expires_at - expected_expiry).total_seconds()) < 5


@pytest.mark.asyncio
async def test_login_sets_session_expiration(session_manager, mock_db_session, mock_user):
    """Test that login sets session expiration time."""
    # Mock database and HTTP session
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = mock_user
    mock_db_session.execute.return_value = result_mock

    # Create proper async mock for aiohttp session
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    session_manager.get_csrf_token = MagicMock(return_value="csrf_token")

    # Mock decrypt_password
    with patch("src.bookwyrm.session_manager.decrypt_password", return_value="password"):
        # Mock HTTP responses
        get_response = MagicMock()
        get_response.status = 200
        get_response.__aenter__ = AsyncMock(return_value=get_response)
        get_response.__aexit__ = AsyncMock(return_value=None)

        post_response = MagicMock()
        post_response.status = 302
        post_response.__aenter__ = AsyncMock(return_value=post_response)
        post_response.__aexit__ = AsyncMock(return_value=None)

        mock_http_session.get = MagicMock(return_value=get_response)
        mock_http_session.post = MagicMock(return_value=post_response)

        await session_manager.login()

    # Verify session expiration was set
    assert mock_user.session_expires_at is not None
    assert mock_user.session_expires_at > datetime.utcnow()

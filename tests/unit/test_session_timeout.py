"""
Unit tests for simplified session validation.

Tests session validation using endpoint testing rather than DB timestamps.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.session import BookWyrmSession
from src.database.models import User


@pytest.fixture
def mock_user():
    """Create a mock user."""
    user = MagicMock(spec=User)
    user.id = 1
    user.username = "testuser"
    user.bookwyrm_username = "testuser"
    user.bookwyrm_password = b"encrypted_password"
    user.bookwyrm_session = b"encrypted_session"
    user.is_active = True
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
async def test_is_session_valid_with_valid_session(session_manager):
    """Test is_session_valid returns True for valid session."""
    # Mock is_authenticated to return True
    session_manager.is_authenticated = AsyncMock(return_value=True)
    
    is_valid = await session_manager.is_session_valid()
    
    assert is_valid is True
    session_manager.is_authenticated.assert_called_once()


@pytest.mark.asyncio
async def test_is_session_valid_with_expired_session(session_manager):
    """Test is_session_valid returns False for expired session."""
    # Mock is_authenticated to return False
    session_manager.is_authenticated = AsyncMock(return_value=False)
    
    is_valid = await session_manager.is_session_valid()
    
    assert is_valid is False
    session_manager.is_authenticated.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_session_with_valid_session(session_manager):
    """Test ensure_session does not re-authenticate if session is valid."""
    # Mock methods
    session_manager.is_session_valid = AsyncMock(return_value=True)
    session_manager.login = AsyncMock()
    
    await session_manager.ensure_session()
    
    # Verify login was NOT called
    session_manager.login.assert_not_called()


@pytest.mark.asyncio
async def test_ensure_session_with_expired_session(session_manager):
    """Test ensure_session re-authenticates if session is expired."""
    # Mock methods
    session_manager.is_session_valid = AsyncMock(return_value=False)
    session_manager.login = AsyncMock()
    
    await session_manager.ensure_session()
    
    # Verify login WAS called
    session_manager.login.assert_called_once()


@pytest.mark.asyncio
async def test_refresh_if_needed_is_alias_for_ensure_session(session_manager):
    """Test that refresh_if_needed calls ensure_session (backward compatibility)."""
    # Mock ensure_session
    session_manager.ensure_session = AsyncMock()
    
    await session_manager.refresh_if_needed()
    
    # Verify ensure_session was called
    session_manager.ensure_session.assert_called_once()


@pytest.mark.asyncio
async def test_ensure_authenticated_is_alias_for_ensure_session(session_manager):
    """Test that ensure_authenticated calls ensure_session (backward compatibility)."""
    # Mock ensure_session
    session_manager.ensure_session = AsyncMock()
    
    await session_manager.ensure_authenticated()
    
    # Verify ensure_session was called
    session_manager.ensure_session.assert_called_once()


@pytest.mark.asyncio
async def test_is_authenticated_detects_redirect_to_login(session_manager):
    """Test that is_authenticated detects session expiration via redirect."""
    # Create mock HTTP session
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    
    # Mock response that redirects to login
    mock_response = MagicMock()
    mock_response.status = 200
    mock_response.url = "https://bookwyrm.example.com/login"
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=None)
    
    mock_http_session.get = MagicMock(return_value=mock_response)
    
    # Mock session cookie exists
    mock_cookie = MagicMock()
    mock_cookie.key = "sessionid"
    mock_cookie.value = "test_session_id"
    mock_http_session.cookie_jar = [mock_cookie]
    
    is_auth = await session_manager.is_authenticated()
    
    assert is_auth is False


@pytest.mark.asyncio
async def test_is_authenticated_detects_401_unauthorized(session_manager):
    """Test that is_authenticated detects 401 unauthorized."""
    # Create mock HTTP session
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    
    # Mock response with 401 status
    mock_response = MagicMock()
    mock_response.status = 401
    mock_response.url = "https://bookwyrm.example.com/"
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=None)
    
    mock_http_session.get = MagicMock(return_value=mock_response)
    
    # Mock session cookie exists
    mock_cookie = MagicMock()
    mock_cookie.key = "sessionid"
    mock_cookie.value = "test_session_id"
    mock_http_session.cookie_jar = [mock_cookie]
    
    is_auth = await session_manager.is_authenticated()
    
    assert is_auth is False


@pytest.mark.asyncio
async def test_is_authenticated_returns_true_for_valid_session(session_manager):
    """Test that is_authenticated returns True for valid session."""
    # Create mock HTTP session
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    
    # Mock successful response
    mock_response = MagicMock()
    mock_response.status = 200
    mock_response.url = "https://bookwyrm.example.com/"
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=None)
    
    mock_http_session.get = MagicMock(return_value=mock_response)
    
    # Mock session cookie exists
    mock_cookie = MagicMock()
    mock_cookie.key = "sessionid"
    mock_cookie.value = "test_session_id"
    mock_http_session.cookie_jar = [mock_cookie]
    
    is_auth = await session_manager.is_authenticated()
    
    assert is_auth is True


@pytest.mark.asyncio
async def test_is_authenticated_returns_false_if_no_session_cookie(session_manager):
    """Test that is_authenticated returns False if session cookie missing."""
    # Create mock HTTP session with no session cookie
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    mock_http_session.cookie_jar = []
    
    is_auth = await session_manager.is_authenticated()
    
    assert is_auth is False
    # Should not make HTTP request if no cookie
    mock_http_session.get.assert_not_called()


@pytest.mark.asyncio
async def test_is_authenticated_handles_exceptions(session_manager):
    """Test that is_authenticated handles exceptions gracefully."""
    # Create mock HTTP session that raises exception
    mock_http_session = AsyncMock()
    session_manager._session = mock_http_session
    
    mock_http_session.get.side_effect = Exception("Network error")
    
    # Mock session cookie exists
    mock_cookie = MagicMock()
    mock_cookie.key = "sessionid"
    mock_cookie.value = "test_session_id"
    mock_http_session.cookie_jar = [mock_cookie]
    
    is_auth = await session_manager.is_authenticated()
    
    # Should return False on exception
    assert is_auth is False

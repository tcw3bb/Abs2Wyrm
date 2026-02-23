"""
Test template for API key authentication system.

Save this file as tests/unit/test_auth.py and run with pytest.

Usage:
    pytest tests/unit/test_auth.py -v
"""

import asyncio
from typing import Any
from unittest.mock import MagicMock

import bcrypt
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from src.auth import (
    cleanup_expired_keys,
    create_api_key,
    list_user_api_keys,
    revoke_api_key,
    rotate_api_key,
)
from src.auth.dependencies import get_current_user, require_scope
from src.auth.middleware import verify_api_key
from src.auth.models import ApiKey


@pytest.mark.asyncio
async def test_create_api_key(db_session: Any, test_user: Any) -> None:
    """Test API key creation with bcrypt hashing."""
    # Create API key
    raw_key = await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Test Key",
        scopes=["books:read", "books:write"],
        days_valid=30,
    )

    # Verify raw key format
    assert len(raw_key) > 20
    assert isinstance(raw_key, str)

    # Query database
    result = await db_session.execute(
        select(ApiKey).where(ApiKey.user_id == test_user.id)
    )
    api_key = result.scalar_one()

    # Verify database record
    assert api_key.name == "Test Key"
    assert api_key.scopes == ["books:read", "books:write"]
    assert api_key.is_active is True
    assert api_key.expires_at is not None

    # Verify bcrypt hash works
    assert bcrypt.checkpw(raw_key.encode("utf-8"), api_key.key_hash.encode("utf-8"))


@pytest.mark.asyncio
async def test_verify_api_key_success(
    db_session: Any, test_user: Any, test_api_key: Any
) -> None:
    """Test successful API key verification."""
    # Mock FastAPI request
    mock_request = MagicMock()
    auth = await verify_api_key(
        request=mock_request, x_api_key=test_api_key["raw_key"], session=db_session
    )

    assert auth["user_id"] == test_user.id
    assert "books:read" in auth["scopes"]
    assert auth["api_key_id"] == test_api_key["id"]


@pytest.mark.asyncio
async def test_verify_api_key_invalid(db_session: Any) -> None:
    """Test API key verification with invalid key."""
    mock_request = MagicMock()
    with pytest.raises(HTTPException) as exc_info:
        await verify_api_key(
            request=mock_request, x_api_key="invalid_key_12345", session=db_session
        )

    assert exc_info.value.status_code == 401
    assert "Invalid API key" in exc_info.value.detail


@pytest.mark.asyncio
async def test_verify_api_key_expired(db_session: Any, test_user: Any) -> None:
    """Test API key verification with expired key."""
    # Create expired key
    raw_key = await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Expired Key",
        scopes=["books:read"],
        days_valid=-1,  # Expired yesterday
    )

    # Verify fails
    mock_request = MagicMock()
    with pytest.raises(HTTPException) as exc_info:
        await verify_api_key(
            request=mock_request, x_api_key=raw_key, session=db_session
        )

    assert exc_info.value.status_code == 401
    assert "expired" in exc_info.value.detail.lower()


@pytest.mark.asyncio
async def test_get_current_user(
    db_session: Any, test_user: Any, test_api_key: Any
) -> None:
    """Test get_current_user dependency."""
    # Mock auth context
    auth = {
        "user_id": test_user.id,
        "scopes": ["books:read"],
        "api_key_id": test_api_key["id"],
    }

    user = await get_current_user(auth=auth, session=db_session)

    assert user.id == test_user.id
    assert user.username == test_user.username
    assert bool(user.is_active) is True


@pytest.mark.asyncio
async def test_require_scope_success(test_api_key: Any) -> None:
    """Test scope requirement check - success case."""
    auth = {
        "user_id": 1,
        "scopes": ["books:read", "books:write"],
        "api_key_id": test_api_key["id"],
    }

    # Create scope checker
    checker = require_scope("books:read")

    # Should not raise
    result = await checker(auth=auth)
    assert result == auth


@pytest.mark.asyncio
async def test_require_scope_failure(test_api_key: Any) -> None:
    """Test scope requirement check - failure case."""
    auth = {
        "user_id": 1,
        "scopes": ["books:read"],  # Missing 'admin' scope
        "api_key_id": test_api_key["id"],
    }

    # Create scope checker
    checker = require_scope("admin")

    # Should raise 403
    with pytest.raises(HTTPException) as exc_info:
        await checker(auth=auth)

    assert exc_info.value.status_code == 403
    assert "admin" in exc_info.value.detail


@pytest.mark.asyncio
async def test_revoke_api_key(db_session: Any, test_user: Any) -> None:
    """Test API key revocation."""
    # Create key
    raw_key = await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Key to Revoke",
        scopes=["books:read"],
        days_valid=365,
    )

    # Get key ID
    result = await db_session.execute(
        select(ApiKey).where(ApiKey.user_id == test_user.id)
    )
    api_key = result.scalar_one()

    # Revoke
    success = await revoke_api_key(db_session, api_key.id)
    assert success is True

    # Verify inactive
    await db_session.refresh(api_key)
    assert api_key.is_active is False

    # Verify can't authenticate
    mock_request = MagicMock()
    with pytest.raises(HTTPException):
        await verify_api_key(
            request=mock_request, x_api_key=raw_key, session=db_session
        )


@pytest.mark.asyncio
async def test_list_user_api_keys(db_session: Any, test_user: Any) -> None:
    """Test listing user API keys."""
    # Create multiple keys
    for i in range(3):
        await create_api_key(
            session=db_session,
            user_id=test_user.id,
            name=f"Key {i}",
            scopes=["books:read"],
            days_valid=365,
        )

    # List keys
    keys = await list_user_api_keys(db_session, test_user.id)

    assert len(keys) == 3
    assert all(key.user_id == test_user.id for key in keys)


@pytest.mark.asyncio
async def test_cleanup_expired_keys(db_session: Any, test_user: Any) -> None:
    """Test cleanup of expired API keys."""
    # Create active key
    await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Active Key",
        scopes=["books:read"],
        days_valid=365,
    )

    # Create expired key
    await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Expired Key",
        scopes=["books:read"],
        days_valid=-1,
    )

    # Run cleanup
    count = await cleanup_expired_keys(db_session)

    assert count == 1

    # Verify expired key is inactive
    result = await db_session.execute(
        select(ApiKey).where(ApiKey.name == "Expired Key")
    )
    expired_key = result.scalar_one()
    assert expired_key.is_active is False


@pytest.mark.asyncio
async def test_rotate_api_key(db_session: Any, test_user: Any) -> None:
    """Test API key rotation."""
    # Create original key
    old_key = await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Original Key",
        scopes=["books:read", "books:write"],
        days_valid=365,
    )

    # Get key ID
    result = await db_session.execute(
        select(ApiKey).where(ApiKey.user_id == test_user.id)
    )
    old_api_key = result.scalar_one()

    # Rotate
    new_key = await rotate_api_key(db_session, old_api_key.id, days_valid=365)

    # Verify new key works
    mock_request = MagicMock()
    auth = await verify_api_key(
        request=mock_request, x_api_key=new_key, session=db_session
    )
    assert auth["user_id"] == test_user.id

    # Verify old key doesn't work
    with pytest.raises(HTTPException):
        await verify_api_key(
            request=mock_request, x_api_key=old_key, session=db_session
        )


@pytest.mark.asyncio
async def test_api_key_last_used_update(
    db_session: Any, test_user: Any, test_api_key: Any
) -> None:
    """Test that last_used_at is updated on authentication."""
    # Get initial last_used_at
    result = await db_session.execute(
        select(ApiKey).where(ApiKey.id == test_api_key["id"])
    )
    api_key = result.scalar_one()
    initial_last_used = api_key.last_used_at

    # Wait a moment
    await asyncio.sleep(0.1)

    # Authenticate
    mock_request = MagicMock()
    await verify_api_key(
        request=mock_request, x_api_key=test_api_key["raw_key"], session=db_session
    )

    # Verify last_used_at updated
    await db_session.refresh(api_key)
    assert api_key.last_used_at is not None
    if initial_last_used:
        assert api_key.last_used_at > initial_last_used


# Fixtures (add to conftest.py)
"""
@pytest.fixture
async def db_session():
    # Create test database session
    async with get_db() as session:
        yield session

@pytest.fixture
async def test_user(db_session):
    # Create test user
    user = User(
        username="testuser",
        abs_password=b"encrypted_password",
        bookwyrm_username="testuser",
        bookwyrm_password=b"encrypted_password",
        is_active=True
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user

@pytest.fixture
async def test_api_key(db_session, test_user):
    # Create test API key
    raw_key = await create_api_key(
        session=db_session,
        user_id=test_user.id,
        name="Test API Key",
        scopes=["books:read", "books:write"],
        days_valid=365
    )

    result = await db_session.execute(
        select(ApiKey).where(ApiKey.user_id == test_user.id)
    )
    api_key = result.scalar_one()

    return {
        "id": api_key.id,
        "raw_key": raw_key
    }
"""

"""
Utility functions for API key management.

Provides helper functions for creating, validating, and managing API keys.
"""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import bcrypt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import ApiKey
from src.database.models import User

logger = logging.getLogger(__name__)


def compute_key_prefix(api_key: str) -> str:
    """
    Compute SHA-256 prefix of API key for fast lookup.

    Args:
        api_key: Raw API key string.

    Returns:
        str: First 16 characters of SHA-256 hash (64 bits).
    """
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


async def create_api_key(
    session: AsyncSession,
    user_id: int,
    name: str,
    scopes: list[str],
    days_valid: int | None = 365,
) -> str:
    """
    Create a new API key for a user.

    Generates a secure random API key, hashes it with bcrypt, and stores
    it in the database. The raw key is returned once and cannot be recovered.

    Args:
        session: Database session.
        user_id: ID of the user to create the key for.
        name: Descriptive name for the key (e.g., "Production Server", "Mobile App").
        scopes: List of permission scopes (e.g., ["books:read", "books:write"]).
        days_valid: Number of days until expiration (None for no expiration).

    Returns:
        str: The raw API key. MUST be saved by caller - cannot be recovered.

    Raises:
        ValueError: If user does not exist.
        SQLAlchemyError: If database operation fails.

    Example:
        async with get_db() as session:
            raw_key = await create_api_key(
                session=session,
                user_id=1,
                name="Web Dashboard",
                scopes=["books:read", "mappings:read"],
                days_valid=365
            )
            print(f"API Key (save this!): {raw_key}")
    """
    # Verify user exists
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise ValueError(f"User with id {user_id} does not exist")

    # Generate secure random key (32 bytes = 256 bits)
    raw_key = secrets.token_urlsafe(32)

    # Compute SHA-256 prefix for fast lookup
    key_prefix = compute_key_prefix(raw_key)

    # Hash with bcrypt (work factor 12 is recommended)
    salt = bcrypt.gensalt(rounds=12)
    key_hash = bcrypt.hashpw(raw_key.encode("utf-8"), salt).decode("utf-8")

    # Calculate expiration
    expires_at = None
    if days_valid is not None:
        expires_at = datetime.now(UTC) + timedelta(days=days_valid)

    # Create API key record
    api_key = ApiKey(
        user_id=user_id,
        key_hash=key_hash,
        key_prefix=key_prefix,
        name=name,
        scopes=scopes if scopes else [],
        is_active=True,
        expires_at=expires_at,
        created_at=datetime.now(UTC),
    )

    session.add(api_key)
    await session.commit()
    await session.refresh(api_key)

    logger.info(f"Created API key {api_key.id} for user {user_id} with scopes {scopes}")

    return raw_key


async def revoke_api_key(session: AsyncSession, api_key_id: int) -> bool:
    """
    Revoke an API key by setting is_active to False.

    Args:
        session: Database session.
        api_key_id: ID of the API key to revoke.

    Returns:
        bool: True if key was revoked, False if not found.

    Example:
        async with get_db() as session:
            revoked = await revoke_api_key(session, key_id=123)
            if revoked:
                print("Key revoked successfully")
    """
    result = await session.execute(select(ApiKey).where(ApiKey.id == api_key_id))
    api_key = result.scalar_one_or_none()

    if not api_key:
        logger.warning(f"API key {api_key_id} not found for revocation")
        return False

    cast(Any, api_key).is_active = False
    await session.commit()

    logger.info(f"Revoked API key {api_key_id} for user {api_key.user_id}")
    return True


async def list_user_api_keys(session: AsyncSession, user_id: int) -> list[ApiKey]:
    """
    List all API keys for a user.

    Args:
        session: Database session.
        user_id: ID of the user.

    Returns:
        list[ApiKey]: List of API key objects (does not include raw keys).

    Example:
        async with get_db() as session:
            keys = await list_user_api_keys(session, user_id=1)
            for key in keys:
                print(f"{key.name}: active={key.is_active}, scopes={key.scopes}")
    """
    result = await session.execute(
        select(ApiKey)
        .where(ApiKey.user_id == user_id)
        .order_by(ApiKey.created_at.desc())
    )
    return list(result.scalars().all())


async def cleanup_expired_keys(session: AsyncSession) -> int:
    """
    Mark expired API keys as inactive.

    Finds all active keys with expires_at in the past and sets
    is_active to False. Should be run periodically as a maintenance task.

    Args:
        session: Database session.

    Returns:
        int: Number of keys deactivated.

    Example:
        async with get_db() as session:
            count = await cleanup_expired_keys(session)
            print(f"Deactivated {count} expired keys")
    """
    now = datetime.now(UTC)

    result = await session.execute(
        select(ApiKey).where(
            ApiKey.is_active.is_(True),
            ApiKey.expires_at.isnot(None),
            ApiKey.expires_at < now,
        )
    )
    expired_keys = result.scalars().all()

    count = 0
    for key in expired_keys:
        cast(Any, key).is_active = False
        count += 1

    await session.commit()

    logger.info(f"Deactivated {count} expired API keys")
    return count


async def rotate_api_key(
    session: AsyncSession, api_key_id: int, days_valid: int | None = 365
) -> str:
    """
    Rotate an API key by creating a new one with same settings.

    Deactivates the old key and creates a new one with the same user,
    name, and scopes. Useful for regular key rotation security practice.

    Args:
        session: Database session.
        api_key_id: ID of the key to rotate.
        days_valid: Number of days until new key expires.

    Returns:
        str: The new raw API key.

    Raises:
        ValueError: If old key does not exist.

    Example:
        async with get_db() as session:
            new_key = await rotate_api_key(session, api_key_id=123)
            print(f"New API Key (save this!): {new_key}")
    """
    # Get old key
    result = await session.execute(select(ApiKey).where(ApiKey.id == api_key_id))
    old_key = result.scalar_one_or_none()

    if not old_key:
        raise ValueError(f"API key {api_key_id} does not exist")

    old_key_user_id = cast(int, old_key.user_id)
    old_key_name = str(old_key.name)
    old_key_scopes_raw = old_key.scopes
    old_key_scopes: list[str] = (
        cast(list[str], old_key_scopes_raw)
        if isinstance(old_key_scopes_raw, list)
        else []
    )

    # Create new key with same settings
    new_raw_key = await create_api_key(
        session=session,
        user_id=old_key_user_id,
        name=f"{old_key_name} (rotated)",
        scopes=old_key_scopes,
        days_valid=days_valid,
    )

    # Deactivate old key
    cast(Any, old_key).is_active = False
    await session.commit()

    logger.info(
        f"Rotated API key {api_key_id} for user {old_key.user_id}, "
        f"new key ID will be created"
    )

    return new_raw_key

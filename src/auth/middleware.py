"""
API key authentication middleware for FastAPI.

Provides verify_api_key dependency for validating API keys from request headers.
"""

import logging
from datetime import datetime
from typing import Optional

import bcrypt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.models import ApiKey
from src.database.session import get_db

logger = logging.getLogger(__name__)


async def verify_api_key(
    x_api_key: str = Header(..., description="API key for authentication"),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """
    Verify API key from X-API-Key header.

    Validates the API key by:
    1. Hashing the provided key with bcrypt
    2. Querying the database for matching hash
    3. Checking if key is active and not expired
    4. Updating last_used_at timestamp

    Args:
        x_api_key: API key from X-API-Key header.
        session: Database session dependency.

    Returns:
        dict: Authentication context with user_id and scopes.
            Format: {"user_id": int, "scopes": list[str], "api_key_id": int}

    Raises:
        HTTPException: 401 Unauthorized if key is invalid, inactive, or expired.

    Example:
        @app.get("/protected")
        async def protected_route(auth: dict = Depends(verify_api_key)):
            user_id = auth["user_id"]
            scopes = auth["scopes"]
    """
    if not x_api_key:
        logger.warning("API key verification failed: No API key provided")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    try:
        # Query all active API keys (we need to check hashes individually)
        result = await session.execute(
            select(ApiKey).where(ApiKey.is_active == True)  # noqa: E712
        )
        api_keys = result.scalars().all()

        # Check each key hash (bcrypt requires checking against stored hash)
        matched_key: Optional[ApiKey] = None
        for api_key in api_keys:
            try:
                if bcrypt.checkpw(
                    x_api_key.encode("utf-8"), api_key.key_hash.encode("utf-8")
                ):
                    matched_key = api_key
                    break
            except (ValueError, AttributeError) as e:
                logger.warning(
                    f"Invalid key hash format for API key {api_key.id}: {e}"
                )
                continue

        if not matched_key:
            logger.warning("API key verification failed: Invalid API key")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        # Check if key is expired
        if matched_key.is_expired():
            logger.warning(
                f"API key verification failed: Key {matched_key.id} expired at {matched_key.expires_at}"
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key expired",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        # Update last used timestamp
        matched_key.last_used_at = datetime.utcnow()
        await session.commit()

        logger.info(
            f"API key {matched_key.id} authenticated for user {matched_key.user_id}"
        )

        return {
            "user_id": matched_key.user_id,
            "scopes": matched_key.scopes if matched_key.scopes else [],
            "api_key_id": matched_key.id,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"API key verification error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "ApiKey"},
        )

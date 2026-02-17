"""
Database helper functions.

Shared utility functions for database operations, including commit/refresh
and safe rollback handling.
"""

import logging
from typing import TypeVar

from sqlalchemy.ext.asyncio import AsyncSession


logger = logging.getLogger(__name__)

# Generic type variable for maintaining type safety in commit_and_refresh
T = TypeVar("T")


async def commit_and_refresh(session: AsyncSession, obj: T) -> T:
    """
    Commit session and refresh object from database.

    Commits the current transaction and refreshes the object to ensure
    all database-generated values (IDs, timestamps, defaults) are loaded.

    Args:
        session: Database session.
        obj: Database model instance to commit and refresh.

    Returns:
        The refreshed object with updated database values.

    Raises:
        SQLAlchemyError: If commit or refresh fails.

    Example:
        user = User(username="test_user")
        session.add(user)
        user = await commit_and_refresh(session, user)
        # user.id and user.created_at are now populated
    """
    await session.commit()
    await session.refresh(obj)
    return obj


async def safe_rollback(session: AsyncSession) -> None:
    """
    Rollback session with error handling.

    Attempts to rollback the session. If rollback fails, logs the error
    but does not re-raise. This is useful in exception handlers where
    you need to ensure cleanup happens even if rollback fails.

    Args:
        session: Database session.

    Example:
        try:
            await session.commit()
        except Exception as e:
            await safe_rollback(session)
            raise
    """
    try:
        await session.rollback()
    except Exception as e:
        logger.error(f"Rollback failed: {e}", exc_info=True)
        # Don't re-raise - this is a best-effort cleanup

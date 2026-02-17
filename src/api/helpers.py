"""
Shared utility functions for API endpoints.

Provides common patterns for user lookup and authorization checks
to reduce code duplication across API modules.
"""

import logging

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import User

logger = logging.getLogger(__name__)


async def get_user_or_404(session: AsyncSession, user_id: int) -> User:
    """
    Retrieve a user by ID or raise 404 if not found.

    Args:
        session: Database session for querying.
        user_id: User ID to retrieve.

    Returns:
        User: The user object if found.

    Raises:
        HTTPException 404: If user with given ID does not exist.

    Example:
        >>> user = await get_user_or_404(session, 123)
        >>> print(user.username)
        "audio_user"
    """
    user = await session.get(User, user_id)

    if user is None:
        logger.warning(f"User not found: ID {user_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    return user


def check_user_authorization(
    current_user: User, target_user_id: int, operation: str
) -> None:
    """
    Check if current user is authorized to perform operation on target user.

    Users can only perform operations on their own data. This function
    validates that the current user's ID matches the target user ID.

    Args:
        current_user: The authenticated user making the request.
        target_user_id: The user ID being accessed/modified.
        operation: Description of the operation (e.g., "access", "update", "delete").

    Returns:
        None: Returns nothing if authorized (validation passes).

    Raises:
        HTTPException 403: If current user is not authorized to perform the operation.

    Example:
        >>> check_user_authorization(current_user, 123, "update user data")
        # Raises 403 if current_user.id != 123
    """
    if current_user.id != target_user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to {operation} for user {target_user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Not authorized to {operation}",
        )

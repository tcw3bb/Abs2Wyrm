"""
Shared utility functions for API endpoints.

Provides common patterns for user lookup and authorization checks
to reduce code duplication across API modules.
"""

import logging
from functools import wraps

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import User

logger = logging.getLogger(__name__)


def handle_db_errors(func):
    """
    Decorator to handle common database and API errors.

    Wraps API endpoint functions to provide consistent error handling for:
    - SQLAlchemyError: Database operations failures (500 error)
    - ValueError: Invalid input validation (400 error)
    - HTTPException: Re-raised as-is to preserve status codes
    - Exception: Unexpected errors (500 error)

    Args:
        func: The async function to wrap (must be a coroutine).

    Returns:
        Wrapped async function with error handling.

    Example:
        @handle_db_errors
        async def create_user(...):
            # Function logic without try/except blocks
            user = User(...)
            session.add(user)
            return await commit_and_refresh(session, user)
    """

    @wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except SQLAlchemyError as e:
            logger.error(f"Database error in {func.__name__}: {e}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database error occurred",
            ) from e
        except ValueError as e:
            logger.warning(f"Validation error in {func.__name__}: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
            ) from e
        except HTTPException:
            # Re-raise HTTPExceptions as-is to preserve status codes and details
            raise
        except Exception as e:
            logger.error(f"Unexpected error in {func.__name__}: {e}", exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Internal server error",
            ) from e

    return wrapper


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
            f"Forbidden: User {current_user.id} attempted to {operation} "
            f"for user {target_user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Not authorized to {operation}",
        )

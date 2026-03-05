"""
Shared utility functions for API endpoints.

Provides common patterns for user lookup and authorization checks
to reduce code duplication across API modules.
"""

import logging
from collections.abc import Callable
from functools import wraps
from typing import Any, cast

from fastapi import Depends, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.auth.middleware import verify_api_key
from src.database.encryption import encrypt_password
from src.database.models import User

logger = logging.getLogger(__name__)


def encrypt_user_passwords(
    abs_password: str | None = None,
    abs_api_key: str | None = None,
    bookwyrm_password: str | None = None,
) -> dict[str, bytes | None]:
    """
    Encrypt user password fields for storage.

    Consolidates password encryption logic used in both user creation
    and user updates. Accepts optional password/key fields and returns
    encrypted versions for database storage.

    Args:
        abs_password: Audiobookshelf password (plain text).
        abs_api_key: Audiobookshelf API key (plain text).
        bookwyrm_password: BookWyrm password (plain text).

    Returns:
        Dictionary with encrypted values for each provided field.
        Keys are database column names (abs_password, abs_api_key, bookwyrm_password).
        Values are None for unprovided fields or encrypted bytes for provided fields.

    Example:
        >>> encrypted = encrypt_user_passwords(
        ...     abs_password="secure_pass",
        ...     bookwyrm_password="another_pass"
        ... )
        >>> encrypted['abs_password']  # bytes (encrypted)
        >>> encrypted['abs_api_key']   # None (not provided)
        >>> encrypted['bookwyrm_password']  # bytes (encrypted)
    """
    return {
        "abs_password": encrypt_password(abs_password) if abs_password else None,
        "abs_api_key": encrypt_password(abs_api_key) if abs_api_key else None,
        "bookwyrm_password": (
            encrypt_password(bookwyrm_password) if bookwyrm_password else None
        ),
    }


def handle_db_errors(func: Callable[..., Any]) -> Callable[..., Any]:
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
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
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
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid request parameters",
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
    current_user_id = cast(int, current_user.id)
    if current_user_id != target_user_id:
        logger.warning(
            f"Forbidden: User {current_user_id} attempted to {operation} "
            f"for user {target_user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Not authorized to {operation}",
        )


def require_user_access() -> Any:
    """
    FastAPI dependency that ensures current user can only access their own resources.

    This dependency automatically validates that the authenticated user's ID
    matches the user_id path parameter, with an exception for admin users who
    can access any user's resources.

    Returns:
        FastAPI dependency that validates user authorization.

    Raises:
        HTTPException 403: If non-admin user attempts to access another user's resources.

    Example:
        @router.get("/users/{user_id}/mappings")
        async def list_mappings(
            user_id: int,
            authorized_user: User = Depends(require_user_access()),
            db: AsyncSession = Depends(get_db),
        ):
            # authorized_user is guaranteed to match user_id or have admin scope
            # No need for manual check_user_authorization() call
            ...
    """

    def _check_authorization(
        current_user: User = Depends(get_current_user),
        user_id: int = Path(gt=0, le=2147483647, description="User ID"),
        auth: dict = Depends(verify_api_key),
    ) -> User:
        """Validate user can access the resource."""
        # Admin bypass: users with admin scope can access any user's resources
        current_user_id = cast(int, current_user.id)
        if "admin" in auth.get("scopes", []):
            logger.debug(
                f"Admin access granted: User {current_user_id} accessing user {user_id}"
            )
            return current_user

        # Regular users can only access their own resources
        if current_user_id != user_id:
            logger.warning(
                f"Forbidden: User {current_user_id} attempted to access "
                f"resources for user {user_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to access this resource",
            )
        return current_user

    return Depends(_check_authorization)

"""
FastAPI dependencies for authentication and authorization.

Provides dependency functions for accessing current user and checking scopes.
"""

import logging
from collections.abc import Callable
from typing import cast

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.middleware import verify_api_key
from src.database.models import User
from src.database.session import get_db

logger = logging.getLogger(__name__)


async def get_current_user(
    auth: dict = Depends(verify_api_key), session: AsyncSession = Depends(get_db)
) -> User:
    """
    Get the current authenticated user from database.

    Retrieves the full User object based on the user_id from the
    verified API key. Ensures the user exists and is active.

    Args:
        auth: Authentication context from verify_api_key dependency.
        session: Database session dependency.

    Returns:
        User: The authenticated user object.

    Raises:
        HTTPException: 401 if user not found or inactive.

    Example:
        @app.get("/me")
        async def get_me(user: User = Depends(get_current_user)):
            return {"username": user.username}
    """
    user_id = auth["user_id"]

    try:
        # Query user by ID
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            logger.warning(f"User {user_id} not found during authentication")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        user_is_active = cast(bool, user.is_active)
        if not user_is_active:
            logger.warning(f"Inactive user {user_id} attempted authentication")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive",
                headers={"WWW-Authenticate": "ApiKey"},
            )

        return cast(User, user)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
            headers={"WWW-Authenticate": "ApiKey"},
        ) from e


def require_scope(scope: str) -> Callable:
    """
    Create a dependency that requires a specific scope.

    Returns a dependency function that checks if the authenticated
    API key has the required scope. Use this for endpoint-level
    authorization.

    Args:
        scope: The required scope (e.g., "books:write", "admin").

    Returns:
        Callable: Dependency function that validates the scope.

    Raises:
        HTTPException: 403 Forbidden if scope is missing.

    Example:
        @app.post("/books", dependencies=[Depends(require_scope("books:write"))])
        async def create_book():
            return {"message": "Book created"}

        @app.delete("/users/{id}", dependencies=[Depends(require_scope("admin"))])
        async def delete_user(id: int):
            return {"message": "User deleted"}
    """

    async def scope_checker(auth: dict = Depends(verify_api_key)) -> dict:
        """
        Check if authenticated API key has required scope.

        Args:
            auth: Authentication context from verify_api_key.

        Returns:
            dict: The auth context if scope check passes.

        Raises:
            HTTPException: 403 Forbidden if scope is missing.
        """
        scopes = auth.get("scopes", [])

        if scope not in scopes:
            logger.warning(
                f"User {auth['user_id']} attempted access without required scope '{scope}'"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions: '{scope}' scope required",
            )

        logger.debug(f"Scope '{scope}' verified for user {auth['user_id']}")
        return auth

    return scope_checker

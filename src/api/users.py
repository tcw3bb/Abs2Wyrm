"""
User management API endpoints.

Provides CRUD operations for user accounts with encrypted password storage
and comprehensive validation.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user, require_scope
from src.database.encryption import encrypt_password
from src.database.models import User
from src.database.session import get_db
from src.middleware.rate_limit import limiter
from src.schemas.users import UserCreateRequest, UserResponse, UserUpdateRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/hour")  # Strict limit for user registration
async def create_user(
    request: Request,  # Required by limiter
    user_request: UserCreateRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    """
    Create a new user account.

    Encrypts passwords before storing in database. Returns user data
    without sensitive information.

    Args:
        request: User creation request with credentials.
        session: Database session.

    Returns:
        UserResponse: Created user data (no passwords).

    Raises:
        HTTPException 400: If username already exists or validation fails.
        HTTPException 500: If database operation fails.

    Example:
        POST /api/users
        {
            "username": "audio_user",
            "abs_password": "secure_pass_123",
            "bookwyrm_username": "bookwyrm_user",
            "bookwyrm_password": "another_pass_456"
        }

        Response 201:
        {
            "id": 1,
            "username": "audio_user",
            "bookwyrm_username": "bookwyrm_user",
            "is_active": true,
            "created_at": "2026-02-10T12:00:00Z",
            "updated_at": "2026-02-10T12:00:00Z"
        }
    """
    try:
        # Encrypt passwords/API keys
        encrypted_abs_password = None
        encrypted_abs_api_key = None

        if user_request.abs_password:
            encrypted_abs_password = encrypt_password(user_request.abs_password)
        if user_request.abs_api_key:
            encrypted_abs_api_key = encrypt_password(user_request.abs_api_key)

        encrypted_bw_password = encrypt_password(user_request.bookwyrm_password)

        # Create user instance
        user = User(
            username=user_request.username,
            abs_password=encrypted_abs_password,
            abs_api_key=encrypted_abs_api_key,
            bookwyrm_username=user_request.bookwyrm_username,
            bookwyrm_password=encrypted_bw_password,
            is_active=True,
        )

        # Add to database
        session.add(user)
        await session.commit()
        await session.refresh(user)

        logger.info(f"Created user: {user.username} (ID: {user.id})")
        return UserResponse.model_validate(user)

    except IntegrityError as e:
        await session.rollback()
        logger.warning(f"User creation failed - duplicate username: {user_request.username}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Username '{user_request.username}' already exists",
        ) from e
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error creating user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create user",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(f"Unexpected error creating user: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.get("", response_model=list[UserResponse])
@limiter.limit("30/minute")  # Admin operations limit
async def list_users(
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)],
    _admin: dict = Depends(require_scope("admin")),
) -> list[UserResponse]:
    """
    List all users.

    Returns all user accounts without sensitive information (passwords).

    Args:
        session: Database session.

    Returns:
        List of UserResponse objects (empty list if no users).

    Raises:
        HTTPException 500: If database operation fails.

    Example:
        GET /api/users

        Response 200:
        [
            {
                "id": 1,
                "username": "user1",
                "bookwyrm_username": "bw_user1",
                "is_active": true,
                "created_at": "2026-02-10T12:00:00Z",
                "updated_at": "2026-02-10T12:00:00Z"
            },
            {
                "id": 2,
                "username": "user2",
                "bookwyrm_username": "bw_user2",
                "is_active": true,
                "created_at": "2026-02-10T12:30:00Z",
                "updated_at": "2026-02-10T12:30:00Z"
            }
        ]
    """
    try:
        result = await session.execute(select(User).order_by(User.id))
        users = result.scalars().all()

        logger.debug(f"Listed {len(users)} users")
        return [UserResponse.model_validate(user) for user in users]

    except SQLAlchemyError as e:
        logger.error(f"Database error listing users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve users",
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error listing users: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.get("/{user_id}", response_model=UserResponse)
@limiter.limit("100/minute")  # Authenticated read limit
async def get_user(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Get a single user by ID.

    Args:
        user_id: User ID to retrieve.
        session: Database session.

    Returns:
        UserResponse: User data (no passwords).

    Raises:
        HTTPException 404: If user not found.
        HTTPException 500: If database operation fails.

    Example:
        GET /api/users/1

        Response 200:
        {
            "id": 1,
            "username": "audio_user",
            "bookwyrm_username": "bookwyrm_user",
            "is_active": true,
            "created_at": "2026-02-10T12:00:00Z",
            "updated_at": "2026-02-10T12:00:00Z"
        }

        Response 404:
        {
            "detail": "User with ID 999 not found"
        }
    """
    # Authorization: Users can only access their own data
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to access user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only access own user data",
        )

    try:
        user = await session.get(User, user_id)

        if user is None:
            logger.warning(f"User not found: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        logger.debug(f"Retrieved user: {user.username} (ID: {user.id})")
        return UserResponse.model_validate(user)

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error retrieving user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve user",
        ) from e
    except Exception as e:
        logger.error(f"Unexpected error retrieving user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.put("/{user_id}", response_model=UserResponse)
@limiter.limit("60/minute")  # Authenticated write limit
async def update_user(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    update_request: UserUpdateRequest,
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """
    Update an existing user.

    Supports partial updates - only provided fields are updated.
    Passwords are re-encrypted if changed.

    Args:
        user_id: User ID to update.
        request: Update request with optional fields.
        session: Database session.

    Returns:
        UserResponse: Updated user data (no passwords).

    Raises:
        HTTPException 404: If user not found.
        HTTPException 400: If username already exists.
        HTTPException 500: If database operation fails.

    Example:
        PUT /api/users/1
        {
            "username": "new_username",
            "is_active": false
        }

        Response 200:
        {
            "id": 1,
            "username": "new_username",
            "bookwyrm_username": "bookwyrm_user",
            "is_active": false,
            "created_at": "2026-02-10T12:00:00Z",
            "updated_at": "2026-02-10T12:05:00Z"
        }
    """
    # Authorization: Users can only update their own data
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to update user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only update own user data",
        )

    try:
        # Retrieve user
        user = await session.get(User, user_id)

        if user is None:
            logger.warning(f"User not found for update: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Track if any fields were updated
        updated_fields = []

        # Update username if provided
        if update_request.username is not None and update_request.username != user.username:
            user.username = update_request.username
            updated_fields.append("username")

        # Update ABS password if provided
        if update_request.abs_password is not None:
            user.abs_password = encrypt_password(update_request.abs_password)
            updated_fields.append("abs_password")

        # Update BookWyrm username if provided
        if (
            update_request.bookwyrm_username is not None
            and update_request.bookwyrm_username != user.bookwyrm_username
        ):
            user.bookwyrm_username = update_request.bookwyrm_username
            updated_fields.append("bookwyrm_username")

        # Update BookWyrm password if provided
        if update_request.bookwyrm_password is not None:
            user.bookwyrm_password = encrypt_password(update_request.bookwyrm_password)
            updated_fields.append("bookwyrm_password")

        # Update is_active if provided
        if update_request.is_active is not None and update_request.is_active != user.is_active:
            user.is_active = update_request.is_active
            updated_fields.append("is_active")

        # Commit changes
        await session.commit()
        await session.refresh(user)

        if updated_fields:
            logger.info(
                f"Updated user {user.username} (ID: {user.id}) - "
                f"fields: {', '.join(updated_fields)}"
            )
        else:
            logger.debug(f"No changes for user {user.username} (ID: {user.id})")

        return UserResponse.model_validate(user)

    except HTTPException:
        raise
    except IntegrityError as e:
        await session.rollback()
        logger.warning(f"User update failed - duplicate username: {update_request.username}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Username '{update_request.username}' already exists",
        ) from e
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error updating user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update user",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(f"Unexpected error updating user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("60/minute")  # Authenticated write limit
async def delete_user(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
) -> None:
    """
    Delete a user account.

    Cascade deletes all related records (book_mappings, sync_states, sync_logs).

    Args:
        user_id: User ID to delete.
        session: Database session.

    Returns:
        None (204 No Content).

    Raises:
        HTTPException 404: If user not found.
        HTTPException 500: If database operation fails.

    Example:
        DELETE /api/users/1

        Response 204: (no content)

        Response 404:
        {
            "detail": "User with ID 999 not found"
        }
    """
    # Authorization: Users can only delete their own account
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to delete user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only delete own user account",
        )

    try:
        # Retrieve user
        user = await session.get(User, user_id)

        if user is None:
            logger.warning(f"User not found for deletion: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Delete user (cascades to related records)
        username = user.username
        await session.delete(user)
        await session.commit()

        logger.info(f"Deleted user: {username} (ID: {user_id})")

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error deleting user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete user",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(f"Unexpected error deleting user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

"""API endpoints for managing book mappings."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.database.models import BookMapping, User
from src.database.session import get_db
from src.middleware.rate_limit import limiter
from src.schemas.mappings import (
    MappingCreate,
    MappingUpdate,
    MappingResponse,
    MappingListResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users/{user_id}/mappings", tags=["mappings"])


@router.get("", response_model=MappingListResponse)
@limiter.limit("100/minute")  # Authenticated read limit
async def list_mappings(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    request: Request,  # Required by limiter
    skip: int = 0,
    limit: int = 100,
    session: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: User = Depends(get_current_user),
) -> MappingListResponse:
    """
    List all book mappings for a user.

    Args:
        user_id: User ID.
        skip: Number of records to skip (pagination).
        limit: Maximum number of records to return.
        session: Database session.

    Returns:
        List of mappings with total count.

    Raises:
        HTTPException 404: If user not found.
        HTTPException 500: If database operation fails.

    Example:
        GET /api/users/1/mappings?skip=0&limit=10

        Response 200:
        {
            "mappings": [
                {
                    "id": 1,
                    "user_id": 1,
                    "abs_library_item_id": "li_abc123",
                    "bookwyrm_book_id": "123456",
                    "confidence_score": 1.0,
                    "is_manual": true,
                    "created_at": "2026-02-10T12:00:00Z"
                }
            ],
            "total": 1
        }
    """
    # Authorization: Users can only access their own mappings
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to access mappings for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only access own mappings",
        )

    try:
        # Verify user exists
        user = await session.get(User, user_id)
        if user is None:
            logger.warning(f"User not found: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Query mappings for user with pagination
        result = await session.execute(
            select(BookMapping)
            .filter_by(user_id=user_id)
            .order_by(BookMapping.id)
            .offset(skip)
            .limit(limit)
        )
        mappings = result.scalars().all()

        # Count total mappings for user
        count_result = await session.execute(
            select(func.count(BookMapping.id)).filter_by(user_id=user_id)
        )
        total = count_result.scalar_one()

        logger.debug(
            f"Listed {len(mappings)} mappings for user {user_id} (total: {total})"
        )
        return MappingListResponse(
            mappings=[MappingResponse.model_validate(m) for m in mappings],
            total=total,
        )

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        logger.error(f"Database error listing mappings for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve mappings",
        ) from e
    except Exception as e:
        logger.error(
            f"Unexpected error listing mappings for user {user_id}: {e}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.post("", response_model=MappingResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("60/minute")  # Authenticated write limit
async def create_mapping(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    mapping: MappingCreate,
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: User = Depends(get_current_user),
) -> MappingResponse:
    """
    Create manual book mapping.

    Args:
        user_id: User ID.
        mapping: Mapping creation data.
        session: Database session.

    Returns:
        Created mapping.

    Raises:
        HTTPException 404: User not found.
        HTTPException 400: Mapping already exists.
        HTTPException 500: Database operation fails.

    Example:
        POST /api/users/1/mappings
        {
            "abs_library_item_id": "li_abc123",
            "bookwyrm_book_id": "123456",
            "confidence_score": 1.0,
            "is_manual": true
        }

        Response 201:
        {
            "id": 1,
            "user_id": 1,
            "abs_library_item_id": "li_abc123",
            "bookwyrm_book_id": "123456",
            "confidence_score": 1.0,
            "is_manual": true,
            "created_at": "2026-02-10T12:00:00Z"
        }
    """
    # Authorization: Users can only create their own mappings
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to create mapping for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only create own mappings",
        )

    try:
        # Verify user exists
        user = await session.get(User, user_id)
        if user is None:
            logger.warning(f"User not found: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Check for duplicate mapping
        existing = await session.execute(
            select(BookMapping).filter_by(
                user_id=user_id,
                abs_library_item_id=mapping.abs_library_item_id,
            )
        )
        if existing.scalar_one_or_none() is not None:
            logger.warning(
                f"Duplicate mapping for user {user_id}, "
                f"abs_item={mapping.abs_library_item_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Mapping for library item '{mapping.abs_library_item_id}' "
                    "already exists"
                ),
            )

        # Create BookMapping object
        new_mapping = BookMapping(
            user_id=user_id,
            abs_library_item_id=mapping.abs_library_item_id,
            bookwyrm_book_id=mapping.bookwyrm_book_id,
            confidence_score=mapping.confidence_score,
            is_manual=mapping.is_manual,
        )

        # Add to DB, commit, refresh
        session.add(new_mapping)
        await session.commit()
        await session.refresh(new_mapping)

        logger.info(
            f"Created mapping: user={user_id}, abs_item={mapping.abs_library_item_id}, "
            f"bw_book={mapping.bookwyrm_book_id}"
        )
        return MappingResponse.model_validate(new_mapping)

    except HTTPException:
        raise
    except IntegrityError as e:
        await session.rollback()
        logger.warning(f"Integrity error creating mapping for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mapping already exists or invalid user ID",
        ) from e
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error creating mapping for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create mapping",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(
            f"Unexpected error creating mapping for user {user_id}: {e}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.patch("/{mapping_id}", response_model=MappingResponse)
@limiter.limit("60/minute")  # Authenticated write limit
async def update_mapping(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    mapping_id: Annotated[int, Path(gt=0, le=2147483647, description="Mapping ID")],
    mapping: MappingUpdate,
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: User = Depends(get_current_user),
) -> MappingResponse:
    """
    Update existing mapping.

    Args:
        user_id: User ID.
        mapping_id: Mapping ID to update.
        mapping: Update data (partial).
        session: Database session.

    Returns:
        Updated mapping.

    Raises:
        HTTPException 404: Mapping not found or doesn't belong to user.
        HTTPException 500: Database operation fails.

    Example:
        PATCH /api/users/1/mappings/1
        {
            "confidence_score": 0.95
        }

        Response 200:
        {
            "id": 1,
            "user_id": 1,
            "abs_library_item_id": "li_abc123",
            "bookwyrm_book_id": "123456",
            "confidence_score": 0.95,
            "is_manual": true,
            "created_at": "2026-02-10T12:00:00Z"
        }
    """
    # Authorization: Users can only update their own mappings
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to update mapping for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only update own mappings",
        )

    try:
        # Query mapping by id and user_id
        result = await session.execute(
            select(BookMapping).filter_by(id=mapping_id, user_id=user_id)
        )
        existing_mapping = result.scalar_one_or_none()

        if existing_mapping is None:
            logger.warning(
                f"Mapping not found or access denied: "
                f"mapping_id={mapping_id}, user_id={user_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mapping with ID {mapping_id} not found",
            )

        # Track updated fields
        updated_fields = []

        # Update only provided fields
        if mapping.confidence_score is not None:
            existing_mapping.confidence_score = mapping.confidence_score
            updated_fields.append("confidence_score")

        if mapping.is_manual is not None:
            existing_mapping.is_manual = mapping.is_manual
            updated_fields.append("is_manual")

        # Commit and refresh
        await session.commit()
        await session.refresh(existing_mapping)

        if updated_fields:
            logger.info(
                f"Updated mapping {mapping_id} for user {user_id} - "
                f"fields: {', '.join(updated_fields)}"
            )
        else:
            logger.debug(f"No changes for mapping {mapping_id}")

        return MappingResponse.model_validate(existing_mapping)

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error updating mapping {mapping_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update mapping",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(
            f"Unexpected error updating mapping {mapping_id}: {e}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e


@router.delete("/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("60/minute")  # Authenticated write limit
async def delete_mapping(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    mapping_id: Annotated[int, Path(gt=0, le=2147483647, description="Mapping ID")],
    request: Request,  # Required by limiter
    session: Annotated[AsyncSession, Depends(get_db)] = None,
    current_user: User = Depends(get_current_user),
) -> None:
    """
    Delete mapping.

    Args:
        user_id: User ID.
        mapping_id: Mapping ID to delete.
        session: Database session.

    Raises:
        HTTPException 404: Mapping not found or doesn't belong to user.
        HTTPException 500: Database operation fails.

    Example:
        DELETE /api/users/1/mappings/1

        Response 204: (no content)

        Response 404:
        {
            "detail": "Mapping with ID 999 not found"
        }
    """
    # Authorization: Users can only delete their own mappings
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to delete mapping for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only delete own mappings",
        )

    try:
        # Query mapping by id and user_id
        result = await session.execute(
            select(BookMapping).filter_by(id=mapping_id, user_id=user_id)
        )
        existing_mapping = result.scalar_one_or_none()

        if existing_mapping is None:
            logger.warning(
                f"Mapping not found or access denied: "
                f"mapping_id={mapping_id}, user_id={user_id}"
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mapping with ID {mapping_id} not found",
            )

        # Delete mapping
        await session.delete(existing_mapping)
        await session.commit()

        logger.info(f"Deleted mapping {mapping_id} for user {user_id}")

    except HTTPException:
        raise
    except SQLAlchemyError as e:
        await session.rollback()
        logger.error(f"Database error deleting mapping {mapping_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete mapping",
        ) from e
    except Exception as e:
        await session.rollback()
        logger.error(
            f"Unexpected error deleting mapping {mapping_id}: {e}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

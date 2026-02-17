"""API endpoints for book utilities (unmatched, search)."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.auth.dependencies import get_current_user
from src.bookwyrm.client import BookWyrmClient
from src.clients.factory import create_abs_client, create_bookwyrm_client
from src.database.models import User
from src.database.session import get_db
from src.middleware.rate_limit import limiter
from src.services.unmatched_books import UnmatchedBooksService
from src.services.bookwyrm_search import BookWyrmSearchService
from src.schemas.mappings import (
    UnmatchedBooksResponse,
    UnmatchedBook,
    BookWyrmSearchRequest,
    BookWyrmSearchResponse,
    BookWyrmSearchResult,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/users/{user_id}", tags=["book-utilities"])


async def get_abs_client(
    user_id: int, db: AsyncSession = Depends(get_db)
) -> AudiobookshelfClient:
    """
    Dependency to get Audiobookshelf client for a user.

    Args:
        user_id: User ID
        db: Database session

    Returns:
        Authenticated AudiobookshelfClient

    Raises:
        HTTPException 404: If user not found
    """
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    # Get config from environment or defaults
    from src.config import get_settings

    settings = get_settings()

    # Create client using factory
    try:
        client = create_abs_client(user=user, abs_url=settings.abs_url)
    except Exception as e:
        logger.error(f"Failed to create ABS client for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create Audiobookshelf client",
        ) from e

    # Authenticate the client
    try:
        await client._login()
        logger.debug(f"Authenticated ABS client for user {user_id}")
    except Exception as e:
        logger.error(f"Failed to authenticate ABS client for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to authenticate with Audiobookshelf",
        ) from e

    return client


async def get_bookwyrm_client(
    user_id: int, db: AsyncSession = Depends(get_db)
) -> BookWyrmClient:
    """
    Dependency to get BookWyrm client for a user.

    Args:
        user_id: User ID
        db: Database session

    Returns:
        Authenticated BookWyrmClient

    Raises:
        HTTPException 404: If user not found
    """
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found",
        )

    # Get config from environment
    from src.config import get_settings

    settings = get_settings()

    # Create client using factory
    try:
        client = create_bookwyrm_client(
            user=user, bookwyrm_domain=settings.bookwyrm_domain
        )
    except Exception as e:
        logger.error(f"Failed to create BookWyrm client for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create BookWyrm client",
        ) from e

    # Initialize session
    try:
        await client.session.initialize()
        logger.debug(f"Created BookWyrm client for user {user_id}")
    except Exception as e:
        logger.error(f"Failed to initialize BookWyrm session for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize BookWyrm session",
        ) from e

    return client


@router.get("/unmatched-books", response_model=UnmatchedBooksResponse)
@limiter.limit("100/minute")  # Authenticated read limit
async def get_unmatched_books(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    request: Request,  # Required by limiter
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
) -> UnmatchedBooksResponse:
    """
    Get ABS books without BookWyrm mappings.

    Args:
        user_id: User ID
        db: Database session

    Returns:
        List of unmatched books

    Raises:
        HTTPException 404: If user not found
        HTTPException 500: If operation fails
    """
    # Authorization: Users can only access their own unmatched books
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to access unmatched books for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only access own unmatched books",
        )

    try:
        # Get user from database
        user = await db.get(User, user_id)
        if not user:
            logger.warning(f"User not found: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Create ABS client
        abs_client = await get_abs_client(user_id, db)

        # Create service
        service = UnmatchedBooksService(abs_client=abs_client, db_session=db)

        # Get unmatched books
        unmatched = await service.get_unmatched_books(user_id)

        logger.info(f"Found {len(unmatched)} unmatched books for user {user_id}")

        return UnmatchedBooksResponse(
            unmatched_books=[UnmatchedBook(**book) for book in unmatched],
            total=len(unmatched),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            f"Error getting unmatched books for user {user_id}: {e}", exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get unmatched books",
        ) from e


@router.post("/search-bookwyrm", response_model=BookWyrmSearchResponse)
@limiter.limit("100/minute")  # Authenticated read limit (search is read-like)
async def search_bookwyrm(
    user_id: Annotated[int, Path(gt=0, le=2147483647, description="User ID")],
    search: BookWyrmSearchRequest,
    request: Request,  # Required by limiter
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: User = Depends(get_current_user),
) -> BookWyrmSearchResponse:
    """
    Search BookWyrm for potential matches.

    Args:
        user_id: User ID
        search: Search parameters
        db: Database session

    Returns:
        List of search results with confidence scores

    Raises:
        HTTPException 404: If user not found
        HTTPException 500: If operation fails
    """
    # Authorization: Users can only search their own BookWyrm instance
    if current_user.id != user_id:
        logger.warning(
            f"Forbidden: User {current_user.id} attempted to search BookWyrm for user {user_id}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: can only search own BookWyrm account",
        )

    try:
        # Get user from database
        user = await db.get(User, user_id)
        if not user:
            logger.warning(f"User not found: ID {user_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with ID {user_id} not found",
            )

        # Create BookWyrm client
        bw_client = await get_bookwyrm_client(user_id, db)

        # Create service
        service = BookWyrmSearchService(bookwyrm_client=bw_client)

        # Search with confidence
        results = await service.search_with_confidence(
            title=search.title, author=search.author, isbn=search.isbn
        )

        logger.info(
            f"Found {len(results)} BookWyrm search results for user {user_id} "
            f"(query: '{search.title}' by '{search.author}')"
        )

        return BookWyrmSearchResponse(
            results=[BookWyrmSearchResult(**result) for result in results],
            total=len(results),
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error searching BookWyrm for user {user_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search BookWyrm",
        ) from e

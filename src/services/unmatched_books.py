"""Service to find Audiobookshelf books without BookWyrm mappings."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.database.models import BookMapping

logger = logging.getLogger(__name__)


class UnmatchedBooksService:
    """Service to find books without BookWyrm mappings."""

    def __init__(self, abs_client: AudiobookshelfClient, db_session: AsyncSession):
        self.abs_client = abs_client
        self.db_session = db_session

    async def get_unmatched_books(
        self, user_id: int, skip: int = 0, limit: int = 100
    ) -> list[dict]:
        """
        Get ABS books without BookWyrm mappings.

        Args:
            user_id: User ID
            skip: Number of records to skip (pagination)
            limit: Maximum number of records to return (max 500)

        Returns:
            List of unmatched book dicts with metadata

        Example:
            [
                {
                    "id": "abc123",
                    "title": "Dune",
                    "author": "Frank Herbert",
                    "isbn": "9780441013593",
                    "asin": None,
                    "duration": 18720.0
                }
            ]
        """
        # Clamp pagination bounds
        skip = max(0, skip)
        limit = min(500, max(1, limit))

        # Get all ABS library items
        logger.info(f"Fetching library items for user {user_id}")
        all_items = await self.abs_client.get_library_items()
        logger.debug(f"Found {len(all_items)} total library items")

        # Query existing mappings for this user
        result = await self.db_session.execute(
            select(BookMapping).where(BookMapping.user_id == user_id)
        )
        mappings = result.scalars().all()
        mapped_ids = {mapping.abs_library_item_id for mapping in mappings}
        logger.debug(f"User {user_id} has {len(mapped_ids)} existing mappings")

        # Filter out books that have mappings
        all_unmatched = [item for item in all_items if item.get("id") not in mapped_ids]
        logger.info(f"Found {len(all_unmatched)} unmatched books for user {user_id}")

        # Apply pagination
        paginated_items = all_unmatched[skip : skip + limit]
        logger.debug(
            f"Returning {len(paginated_items)} unmatched books (skip={skip}, limit={limit})"
        )

        # Transform to simplified format
        unmatched_books = []
        for item in paginated_items:
            try:
                media = item.get("media", {})
                metadata = media.get("metadata", {})

                book = {
                    "id": item.get("id", ""),
                    "title": metadata.get("title", "Unknown"),
                    "author": metadata.get("authorName", "Unknown"),
                    "isbn": metadata.get("isbn"),
                    "asin": metadata.get("asin"),
                    "duration": media.get("duration", 0.0),
                }
                unmatched_books.append(book)
            except Exception as e:
                logger.warning(
                    f"Failed to parse library item {item.get('id')}: {e}",
                    exc_info=True,
                )
                continue

        return unmatched_books

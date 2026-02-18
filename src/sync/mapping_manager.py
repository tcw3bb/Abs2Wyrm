"""
Book mapping management.

Handles creation and retrieval of Audiobookshelf <-> BookWyrm book mappings.
"""

import asyncio
import logging
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.client import BookWyrmClient
from src.constants import (
    CONFIDENCE_AUTO_ADD_THRESHOLD,
    CONFIDENCE_MANUAL_REVIEW_THRESHOLD,
)
from src.database.models import BookMapping, User
from src.matching import BookMatcher

logger = logging.getLogger(__name__)


class MappingManager:
    """
    Manages book mappings between Audiobookshelf and BookWyrm.

    Coordinates the following operations:
    1. Check for existing mappings in database
    2. Match new books using BookMatcher
    3. Create mappings with appropriate confidence thresholds
    4. Add books to BookWyrm shelves
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        book_matcher: BookMatcher,
        db_session: AsyncSession,
        auto_add_threshold: float = CONFIDENCE_AUTO_ADD_THRESHOLD,
    ):
        """
        Initialize mapping manager.

        Args:
            bookwyrm_client: BookWyrm API client.
            book_matcher: Book matching service.
            db_session: Database session.
            auto_add_threshold: Minimum confidence for auto-add (default CONFIDENCE_AUTO_ADD_THRESHOLD).
        """
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.db_session = db_session
        self.auto_add_threshold = auto_add_threshold

        # Database lock for concurrent operations
        self._db_lock = asyncio.Lock()

    async def get_or_create_mapping(
        self, user_id: int, abs_book: dict[str, Any], start_date: str | None = None
    ) -> BookMapping | None:
        """
        Get existing mapping or create new one via BookMatcher.

        Args:
            user_id: User ID.
            abs_book: Audiobookshelf book metadata.
            start_date: Optional start date in YYYY-MM-DD format (for adding to shelf).

        Returns:
            BookMapping if found or created, None otherwise.
        """
        abs_book_id = abs_book.get("id")

        # 1. Check database for existing mapping
        stmt = select(BookMapping).where(
            BookMapping.user_id == user_id,
            BookMapping.abs_library_item_id == abs_book_id,
        )
        result = await self.db_session.execute(stmt)
        mapping = result.scalar_one_or_none()

        if mapping:
            logger.debug(f"Found existing mapping for {abs_book_id}")
            return cast(BookMapping, mapping)

        # 2. Check user's auto_add_books preference
        stmt_user = select(User).where(User.id == user_id)
        result_user = await self.db_session.execute(stmt_user)
        user = result_user.scalar_one_or_none()

        if user is None or not cast(bool, user.auto_add_books):
            logger.info(
                f"Auto-add disabled for user {user_id}, skipping automatic match for {abs_book_id}"
            )
            return None

        # 3. No mapping exists - use BookMatcher to find match
        logger.info(f"No mapping found for {abs_book_id}, attempting to match...")

        match_result = await self.book_matcher.match_book(abs_book)

        if not match_result.success:
            title = abs_book.get("title", "Unknown")
            author = abs_book.get("author", "Unknown")
            isbn = abs_book.get("isbn", "N/A")
            asin = abs_book.get("asin", "N/A")

            logger.warning(
                f"❌ No match found for '{title}' by {author} "
                f"(ISBN: {isbn}, ASIN: {asin})"
            )
            logger.warning(
                "💡 Tip: This book may not exist in BookWyrm's database. "
                "Try manually adding it at https://bookwyrm.social/create-book "
                "or use the /mappings UI to create a manual mapping."
            )
            return None

        # 4. Check confidence and decide action
        confidence_score = match_result.confidence.score

        if confidence_score >= self.auto_add_threshold:
            if abs_book_id is None:
                logger.warning("Cannot create mapping: abs_book is missing 'id'")
                return None
            if match_result.book_id is None:
                logger.warning("Cannot create mapping: match result missing book_id")
                return None

            # Auto-add with high confidence
            logger.info(
                f"Auto-adding book mapping: {abs_book.get('title')} -> "
                f"{match_result.book_id} (confidence: {confidence_score:.3f})"
            )
            mapping = await self._create_mapping(
                user_id=user_id,
                abs_book_id=str(abs_book_id),
                bookwyrm_book_id=int(match_result.book_id),
                confidence_score=confidence_score,
                is_manual=False,
            )

            # Add book to BookWyrm "reading" shelf so progress updates work
            # This must happen before any progress updates, otherwise BookWyrm returns 404
            try:
                await self.bookwyrm_client.add_to_shelf(
                    book_id=int(match_result.book_id),
                    shelf_name="reading",
                    start_date=start_date,
                )
                logger.info(
                    f"Added book {match_result.book_id} to 'reading' shelf "
                    f"for user {user_id}"
                    + (f" with start date {start_date}" if start_date else "")
                )
            except Exception as e:
                # Book might already be on shelf - that's OK, we can still update progress
                logger.warning(
                    f"Failed to add book {match_result.book_id} to shelf "
                    f"(may already exist): {e}"
                )
                # Continue anyway - the mapping is already created

            return mapping

        if confidence_score >= CONFIDENCE_MANUAL_REVIEW_THRESHOLD:
            # Medium confidence - suggest for manual review
            logger.warning(
                f"Manual review needed for: {abs_book.get('title')} -> "
                f"{match_result.book_id} (confidence: {confidence_score:.3f})"
            )
            return None

        # Low confidence - skip
        logger.warning(
            f"Skipping low confidence match for: {abs_book.get('title')} "
            f"(confidence: {confidence_score:.3f})"
        )
        return None

    async def _create_mapping(
        self,
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: int,
        confidence_score: float,
        is_manual: bool,
    ) -> BookMapping:
        """
        Create new book mapping in database.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            bookwyrm_book_id: BookWyrm book ID.
            confidence_score: Match confidence score.
            is_manual: Whether mapping was created manually.

        Returns:
            Newly created BookMapping.
        """
        async with self._db_lock:
            try:
                mapping = BookMapping(
                    user_id=user_id,
                    abs_library_item_id=abs_book_id,
                    bookwyrm_book_id=str(bookwyrm_book_id),
                    confidence_score=confidence_score,
                    is_manual=is_manual,
                )

                self.db_session.add(mapping)
                await self.db_session.commit()
                await self.db_session.refresh(mapping)

                logger.info(
                    f"Created mapping: {abs_book_id} -> {bookwyrm_book_id} "
                    f"(confidence: {confidence_score:.3f}, manual: {is_manual})"
                )

                return mapping

            except IntegrityError:
                # Mapping already exists (concurrent creation), fetch it
                await self.db_session.rollback()
                stmt = select(BookMapping).where(
                    BookMapping.user_id == user_id,
                    BookMapping.abs_library_item_id == abs_book_id,
                )
                result = await self.db_session.execute(stmt)
                existing_mapping = result.scalar_one_or_none()

                if existing_mapping:
                    logger.debug(
                        f"Mapping already exists (concurrent creation): {abs_book_id} -> "
                        f"{existing_mapping.bookwyrm_book_id}"
                    )
                    return cast(BookMapping, existing_mapping)
                raise  # Re-raise if we can't find the mapping

            except Exception as e:
                await self.db_session.rollback()
                logger.error(f"Error creating mapping: {e}")
                raise

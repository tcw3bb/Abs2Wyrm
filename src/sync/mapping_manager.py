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

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.config import get_settings
from src.constants import (
    CONFIDENCE_AUTO_ADD_THRESHOLD,
    CONFIDENCE_MANUAL_REVIEW_THRESHOLD,
)
from src.database.models import BookMapping, User
from src.matching import BookMatcher
from src.services.book_create_requests import BookCreateRequestService
from src.utils.alerting import AlertLevel, get_alerter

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
        audiobookshelf_client: AudiobookshelfClient,
        auto_add_threshold: float = CONFIDENCE_AUTO_ADD_THRESHOLD,
    ):
        """
        Initialize mapping manager.

        Args:
            bookwyrm_client: BookWyrm API client.
            book_matcher: Book matching service.
            db_session: Database session.
            audiobookshelf_client: Audiobookshelf API client.
            auto_add_threshold: Minimum confidence for auto-add (default CONFIDENCE_AUTO_ADD_THRESHOLD).
        """
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.db_session = db_session
        self.audiobookshelf_client = audiobookshelf_client
        self.auto_add_threshold = auto_add_threshold

        # Database lock for concurrent operations
        self._db_lock = asyncio.Lock()

    async def _queue_book_create_request(
        self,
        user_id: int,
        abs_book: dict[str, Any],
        start_date: str | None = None,
    ) -> None:
        """Create a pending book-create approval request and notify via ntfy."""
        settings = get_settings()
        if not settings.enable_book_create:
            return
        if settings.book_create_approval_mode != "ntfy":
            return
        if not settings.public_base_url or not settings.book_create_approval_secret:
            logger.warning(
                "Book create approval is enabled but PUBLIC_BASE_URL or BOOK_CREATE_APPROVAL_SECRET is missing"
            )
            return

        abs_book_id = abs_book.get("id")
        if abs_book_id is None:
            return

        service = BookCreateRequestService(self.db_session)
        request_result = await service.create_pending_request(
            user_id=user_id,
            abs_library_item_id=str(abs_book_id),
            payload_json={
                "title": abs_book.get("title"),
                "author": abs_book.get("author"),
                "isbn": abs_book.get("isbn"),
                "asin": abs_book.get("asin"),
                "cover_url": abs_book.get("cover_url"),
                "start_date": start_date,
            },
            risk_reason="No BookWyrm match found",
            secret_key=settings.book_create_approval_secret,
            ttl_minutes=settings.book_create_approval_ttl_minutes,
        )

        if request_result.approve_token == "":
            logger.info(
                "Book create request already exists for abs item %s (user %s)",
                abs_book_id,
                user_id,
            )
            return

        links = service.build_action_links(
            request_id=int(cast(Any, request_result.request.id)),
            approve_token=request_result.approve_token,
            reject_token=request_result.reject_token,
            public_base_url=settings.public_base_url,
        )

        try:
            alerter = get_alerter()
            await alerter.send_alert(
                title="Book Create Approval Needed",
                message=(
                    f"Request #{request_result.request.id}\n"
                    f"User: {user_id}\n"
                    f"Title: {abs_book.get('title', 'Unknown')}\n"
                    f"Author: {abs_book.get('author', 'Unknown')}\n"
                    f"ISBN: {abs_book.get('isbn', 'N/A')}\n"
                    f"Cover: {abs_book.get('cover_url', 'N/A')}\n"
                    f"Approve: {links.approve_url}\n"
                    f"Reject: {links.reject_url}"
                ),
                level=AlertLevel.WARNING,
                tags=["bookwyrm", "approval"],
                alert_key=f"book_create_request_{request_result.request.id}",
            )
        except Exception as e:
            logger.warning("Failed to send ntfy approval alert: %s", e)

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
            return mapping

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
            settings = get_settings()
            title = abs_book.get("title", "Unknown")
            logger.warning(
                f"❌ No primary match found for '{title}' by {abs_book.get('author', 'Unknown')} "
                f"(ISBN: {abs_book.get('isbn', 'N/A')}, ASIN: {abs_book.get('asin', 'N/A')})"
            )

            # Try ABS Quick Match if no identifiers and setting enabled
            has_identifier = abs_book.get("isbn") or abs_book.get("asin")
            library_item_id = abs_book.get("id")
            if (
                settings.enable_abs_quick_match
                and not has_identifier
                and library_item_id
            ):
                logger.info(
                    f"Triggering ABS Quick Match for '{title}' (no ISBN/ASIN)..."
                )
                try:
                    quick_match_result = (
                        await self.audiobookshelf_client.match_library_item(
                            str(library_item_id),
                            provider="audible",
                            override_cover=False,
                            override_details=True,
                        )
                    )
                    if quick_match_result.get("updated"):
                        enriched = (
                            await self.audiobookshelf_client.get_library_metadata(
                                str(library_item_id)
                            )
                        )
                        abs_book = {
                            "id": enriched.id,
                            "title": enriched.title,
                            "author": enriched.author,
                            "isbn": enriched.isbn,
                            "asin": enriched.asin,
                            "cover_url": getattr(enriched, "cover_url", None),
                        }
                        logger.info(
                            f"Quick Match updated '{title}': "
                            f"ISBN={enriched.isbn}, ASIN={enriched.asin}"
                        )
                        match_result = await self.book_matcher.match_book(abs_book)
                    else:
                        logger.info(f"ABS Quick Match found no result for '{title}'")
                except Exception as e:
                    logger.warning(f"ABS Quick Match failed for '{title}': {e}")

        # If still no match after Quick Match, try creation workflow
        if not match_result.success:
            settings = get_settings()
            title = abs_book.get("title", "Unknown")
            author = abs_book.get("author", "Unknown")
            isbn = abs_book.get("isbn", "N/A")
            asin = abs_book.get("asin", "N/A")

            # Try automatic book creation if enabled
            if (
                settings.enable_book_create
                and settings.book_create_approval_mode == "none"
            ):
                logger.info(f"Attempting automatic book creation for '{title}'...")

                try:
                    # Secondary fuzzy match check at 0.6 threshold to prevent duplicates
                    secondary_match = await self.book_matcher.match_book(
                        abs_book, min_confidence=0.6
                    )
                    if secondary_match.success:
                        logger.warning(
                            f"⚠️ Potential duplicate detected (confidence: {secondary_match.confidence.score:.3f}): "
                            f"'{title}' matches existing BookWyrm book {secondary_match.book_id}. "
                            f"Skipping automatic creation to prevent duplicates."
                        )
                        return None

                    # Validate required fields
                    if not title or title.strip() == "Unknown" or not title.strip():
                        logger.error("Cannot create book: missing title")
                        return None

                    if not author or author.strip() == "Unknown" or not author.strip():
                        logger.error(f"Cannot create book '{title}': missing author")
                        return None

                    # Get library metadata for additional fields including duration
                    library_item_id = abs_book.get("id")
                    if not library_item_id:
                        logger.error(
                            f"Cannot create book '{title}': missing library item ID"
                        )
                        return None

                    try:
                        metadata = (
                            await self.audiobookshelf_client.get_library_metadata(
                                str(library_item_id)
                            )
                        )
                    except Exception as e:
                        logger.error(f"Failed to fetch metadata for '{title}': {e}")
                        return None

                    # Validate duration (if available)
                    if metadata.duration is not None and metadata.duration <= 0:
                        logger.error(
                            f"Cannot create book '{title}': invalid duration {metadata.duration}. "
                            f"Run validation script to fix: python scripts/validate_abs_metadata.py"
                        )
                        return None

                    # Download cover image
                    cover_bytes = None
                    cover_filename = None
                    cover_content_type = None

                    try:
                        cover_result = await self.audiobookshelf_client.get_cover_image(
                            str(library_item_id)
                        )
                        if cover_result:
                            cover_bytes, cover_content_type, cover_filename = (
                                cover_result
                            )
                            logger.debug(
                                f"Downloaded cover image for '{title}' ({len(cover_bytes)} bytes)"
                            )
                    except Exception as e:
                        logger.warning(
                            f"Failed to download cover for '{title}': {e}, will use URL fallback"
                        )

                    # Create book in BookWyrm
                    logger.info(f"Creating book in BookWyrm: '{title}' by {author}")

                    bw_book_id = await self.bookwyrm_client.create_book_from_metadata(
                        title=title.strip(),
                        author=author.strip(),
                        isbn=isbn if isbn != "N/A" else None,
                        asin=asin if asin != "N/A" else None,
                        cover_image_bytes=cover_bytes,
                        cover_image_filename=cover_filename,
                        cover_image_content_type=cover_content_type,
                        cover_url=(
                            abs_book.get("cover_url") if not cover_bytes else None
                        ),
                        description=metadata.description,
                        subtitle=metadata.subtitle,
                        publishers=metadata.publisher,
                        published_date=metadata.published_year,
                        physical_format="AudiobookFormat",
                    )

                    logger.info(
                        f"✅ Successfully created book in BookWyrm: {bw_book_id}"
                    )

                    # Create mapping with perfect confidence (it's a manual creation)
                    mapping = await self._create_mapping(
                        user_id=user_id,
                        abs_book_id=str(library_item_id),
                        bookwyrm_book_id=bw_book_id,
                        confidence_score=1.0,
                        is_manual=False,  # Auto-created, not manually mapped
                    )

                    # Add book to BookWyrm "reading" shelf
                    try:
                        await self.bookwyrm_client.add_to_shelf(
                            book_id=bw_book_id,
                            shelf_name="reading",
                            start_date=start_date,
                        )
                        logger.info(
                            f"Added book {bw_book_id} to 'reading' shelf"
                            + (f" with start date {start_date}" if start_date else "")
                        )
                    except Exception as e:
                        logger.warning(
                            f"Failed to add book {bw_book_id} to shelf (may already exist): {e}"
                        )

                    return mapping

                except Exception as e:
                    logger.error(
                        f"Failed to auto-create book '{title}': {e}", exc_info=True
                    )
                    # Fall through to manual creation workflow

            # Manual creation workflow (ntfy approval or disabled)
            create_book_url = f"https://{settings.bookwyrm_domain}/create-book"
            logger.warning(
                "💡 Tip: This book may not exist in BookWyrm's database. "
                f"Try manually adding it at {create_book_url} "
                "or use the /mappings UI to create a manual mapping."
            )
            try:
                await self._queue_book_create_request(
                    user_id=user_id, abs_book=abs_book, start_date=start_date
                )
            except Exception as e:
                logger.warning(f"Failed to queue book create request: {e}")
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
                    return existing_mapping
                raise  # Re-raise if we can't find the mapping

            except Exception as e:
                await self.db_session.rollback()
                logger.error(f"Error creating mapping: {e}")
                raise

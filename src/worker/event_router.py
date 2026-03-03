"""
Event router for validating and routing Audiobookshelf progress events.

Validates incoming WebSocket events and routes them to the ProgressSyncer
for processing.
"""

import logging
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.database.models import User
from src.matching import BookMatcher
from src.sync.pause_detector import PauseDetector
from src.sync.progress_syncer import ProgressSyncer

logger = logging.getLogger(__name__)


class ProgressEvent(BaseModel):
    """
    Schema for Audiobookshelf progress event.

    This matches the structure of the WebSocket event data.
    """

    library_item_id: str = Field(..., alias="libraryItemId")
    progress: float = Field(..., ge=0.0, le=1.0)
    current_time: float = Field(..., alias="currentTime", ge=0.0)
    duration: float = Field(..., gt=0.0)
    is_finished: bool = Field(..., alias="isFinished")

    model_config = {"populate_by_name": True}


class EventRouter:
    """
    Routes Audiobookshelf progress events to ProgressSyncer.

    Validates event data, enriches with user context, and coordinates
    progress synchronization to BookWyrm.
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        book_matcher: BookMatcher,
        pause_detector: PauseDetector,
        audiobookshelf_client: AudiobookshelfClient | None = None,
        dry_run: bool = False,
    ):
        """
        Initialize event router.

        Args:
            bookwyrm_client: BookWyrm API client.
            book_matcher: Book matching service.
            pause_detector: Pause detection service.
            audiobookshelf_client: Optional Audiobookshelf API client (required for auto-book creation).
            dry_run: Whether to run in dry-run mode (logs actions without making changes).
        """
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.pause_detector = pause_detector
        self.audiobookshelf_client = audiobookshelf_client
        self.dry_run = dry_run

    async def validate_and_route(
        self,
        user_id: int,
        user: User,
        raw_event: dict[str, Any],
        db_session: AsyncSession,
    ) -> bool:
        """
        Validate event and route to ProgressSyncer.

        Args:
            user_id: User ID.
            user: User model instance.
            raw_event: Raw event data from WebSocket.
            db_session: Database session.

        Returns:
            True if sync was successful, False otherwise.
        """
        try:
            # 1. Validate event data with Pydantic schema
            logger.debug(f"Validating event for user {user_id}: {raw_event}")
            progress_event = ProgressEvent(**raw_event)
            logger.debug(f"Event validation successful: {progress_event}")

            # 2. Get library item metadata (for book title, author, etc.)
            # Note: We need to fetch metadata from ABS API to get book details
            # For now, we'll construct a minimal abs_book dict from event data
            # This will be enhanced by the worker which has access to ABS client
            abs_book = {
                "id": progress_event.library_item_id,
                "title": "Unknown",  # Will be enriched by caller
                "author": "Unknown",  # Will be enriched by caller
            }

            # 3. Create ProgressSyncer instance with user's auto_add threshold
            # Note: audiobookshelf_client is required for auto-book creation feature
            if not self.audiobookshelf_client:
                logger.warning(
                    "EventRouter initialized without AudiobookshelfClient - "
                    "automatic book creation will not be available"
                )

            syncer = ProgressSyncer(
                bookwyrm_client=self.bookwyrm_client,
                book_matcher=self.book_matcher,
                pause_detector=self.pause_detector,
                db_session=db_session,
                audiobookshelf_client=self.audiobookshelf_client,  # type: ignore
                auto_add_threshold=0.90,  # Could be user-configurable
                dry_run=self.dry_run,
            )

            # 4. Call sync_progress with event data
            logger.info(
                f"Routing progress event to syncer: user={user_id}, "
                f"book={progress_event.library_item_id}, "
                f"progress={progress_event.progress:.2%}"
            )

            success = await syncer.sync_progress(
                user_id=user_id,
                abs_book=abs_book,
                current_time=progress_event.current_time,
                duration=progress_event.duration,
                is_finished=progress_event.is_finished,
            )

            if success:
                logger.info(
                    f"Successfully routed event for user {user_id}, "
                    f"book {progress_event.library_item_id}"
                )
            else:
                logger.warning(
                    f"Sync not performed for user {user_id}, "
                    f"book {progress_event.library_item_id}"
                )

            return success

        except ValidationError as e:
            logger.error(
                f"Event validation failed for user {user_id}: {e.errors()}",
                exc_info=True,
            )
            return False

        except Exception as e:
            logger.error(
                f"Error routing event for user {user_id}: {e}",
                exc_info=True,
            )
            return False

    async def enrich_event_with_metadata(
        self,
        event: dict[str, Any],
        library_item_id: str,
        abs_client: Any,
    ) -> dict[str, Any]:
        """
        Enrich event with book metadata from Audiobookshelf.

        Args:
            event: Raw event data.
            library_item_id: Library item ID.
            abs_client: Audiobookshelf client instance.

        Returns:
            Enriched event with title, author, isbn, asin.
        """
        try:
            # Fetch metadata from Audiobookshelf
            metadata = await abs_client.get_library_metadata(library_item_id)

            # Add metadata to event
            event["title"] = metadata.title
            event["author"] = metadata.author
            event["isbn"] = metadata.isbn
            event["asin"] = metadata.asin

            logger.debug(
                f"Enriched event with metadata: {metadata.title} by {metadata.author}"
            )

            return event

        except Exception as e:
            logger.warning(
                f"Failed to enrich event with metadata for {library_item_id}: {e}"
            )
            # Return event with unknown metadata
            event["title"] = "Unknown"
            event["author"] = "Unknown"
            return event

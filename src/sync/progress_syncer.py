"""
Progress synchronization orchestrator.

Coordinates book matching, pause detection, and progress updates
to sync Audiobookshelf listening progress to BookWyrm.
"""

import logging
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.constants import (
    CONFIDENCE_AUTO_ADD_THRESHOLD,
    DEFAULT_CIRCUIT_BREAKER_THRESHOLD,
    DEFAULT_CIRCUIT_BREAKER_TIMEOUT,
)
from src.matching import BookMatcher
from src.monitoring.metrics import MetricsInstrumentor
from src.sync.bookwyrm_syncer import BookWyrmSyncer
from src.sync.mapping_manager import MappingManager
from src.sync.pause_detector import PauseDetector
from src.sync.progress_converter import ProgressConverter
from src.sync.sync_state_manager import SyncStateManager
from src.utils.circuit_breaker import CircuitBreaker
from src.utils.date_utils import timestamp_ms_to_date

logger = logging.getLogger(__name__)


class ProgressSyncer:
    """
    Orchestrates progress synchronization from Audiobookshelf to BookWyrm.

    Coordinates the following operations:
    1. Convert time-based progress to percentage
    2. Check if sync should occur (pause detection)
    3. Match ABS book to BookWyrm book (if needed)
    4. Update progress in BookWyrm
    5. Track sync state in database

    Implements idempotency and conflict resolution.
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        book_matcher: BookMatcher,
        pause_detector: PauseDetector,
        db_session: AsyncSession,
        audiobookshelf_client: AudiobookshelfClient,
        auto_add_threshold: float = CONFIDENCE_AUTO_ADD_THRESHOLD,
        circuit_breaker_threshold: int = DEFAULT_CIRCUIT_BREAKER_THRESHOLD,
        circuit_breaker_timeout: float = DEFAULT_CIRCUIT_BREAKER_TIMEOUT,
        dry_run: bool = False,
    ):
        """
        Initialize progress syncer.

        Args:
            bookwyrm_client: BookWyrm API client.
            book_matcher: Book matching service.
            pause_detector: Pause detection service.
            db_session: Database session.
            audiobookshelf_client: Audiobookshelf API client.
            auto_add_threshold: Minimum confidence for auto-add (default CONFIDENCE_AUTO_ADD_THRESHOLD).
            circuit_breaker_threshold: Failures before opening circuit (default DEFAULT_CIRCUIT_BREAKER_THRESHOLD).
            circuit_breaker_timeout: Seconds before attempting reset (default DEFAULT_CIRCUIT_BREAKER_TIMEOUT).
            dry_run: If True, logs actions without making actual changes to BookWyrm.
        """
        self.pause_detector = pause_detector
        self.db_session = db_session
        self.progress_converter = ProgressConverter()

        # Backward-compatible attributes used by older tests/helpers.
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.auto_add_threshold = auto_add_threshold

        # Error recovery components
        self.circuit_breakers: dict[int, CircuitBreaker] = {}
        self.circuit_breaker_threshold = circuit_breaker_threshold
        self.circuit_breaker_timeout = circuit_breaker_timeout

        # Dry-run mode
        self.dry_run = dry_run

        # Delegate managers
        self.mapping_manager = MappingManager(
            bookwyrm_client=bookwyrm_client,
            book_matcher=book_matcher,
            db_session=db_session,
            audiobookshelf_client=audiobookshelf_client,
            auto_add_threshold=auto_add_threshold,
        )
        self.sync_state_manager = SyncStateManager(db_session=db_session)
        self.bookwyrm_syncer = BookWyrmSyncer(
            bookwyrm_client=bookwyrm_client,
            db_session=db_session,
            circuit_breakers=self.circuit_breakers,
        )

    def _get_circuit_breaker(self, user_id: int) -> CircuitBreaker:
        """
        Get or create circuit breaker for a user.

        Args:
            user_id: User ID.

        Returns:
            CircuitBreaker instance for the user.
        """
        if user_id not in self.circuit_breakers:
            self.circuit_breakers[user_id] = CircuitBreaker(
                failure_threshold=self.circuit_breaker_threshold,
                reset_timeout=self.circuit_breaker_timeout,
                name=f"user_{user_id}_bookwyrm",
            )

        return self.circuit_breakers[user_id]

    async def sync_progress(
        self,
        user_id: int,
        abs_book: dict[str, Any],
        current_time: float,
        duration: float,
        is_finished: bool = False,
        started_at: int | None = None,
        finished_at: int | None = None,
    ) -> bool:
        """
        Sync progress from Audiobookshelf to BookWyrm.

        Args:
            user_id: User ID.
            abs_book: Audiobookshelf book metadata dict with keys:
                - id: Library item ID (required)
                - title: Book title (required)
                - author: Author name (optional)
                - isbn: ISBN (optional)
                - asin: ASIN (optional)
            current_time: Current playback position in seconds.
            duration: Total audiobook duration in seconds.
            is_finished: Whether book is marked as finished.
            started_at: Optional timestamp (milliseconds) when book was started.
            finished_at: Optional timestamp (milliseconds) when book was finished.

        Returns:
            True if sync was successful, False otherwise.

        Examples:
            >>> syncer = ProgressSyncer(client, matcher, detector, session)
            >>> abs_book = {
            ...     "id": "abs_123",
            ...     "title": "Dune",
            ...     "author": "Frank Herbert",
            ...     "isbn": "9780441013593"
            ... }
            >>> success = await syncer.sync_progress(
            ...     user_id=1,
            ...     abs_book=abs_book,
            ...     current_time=3600,
            ...     duration=7200,
            ...     is_finished=False,
            ...     started_at=1668120083771,
            ...     finished_at=None
            ... )
        """
        start_time = time.time()
        try:
            # Dry-run mode: log what would be synced but don't actually sync
            if self.dry_run:
                abs_book_id = abs_book.get("id")
                progress_fraction = self.progress_converter.time_to_percentage(
                    current_time, duration
                )
                progress_percent = progress_fraction * 100.0
                logger.info(
                    f"[DRY-RUN] Would sync progress for user {user_id}, book {abs_book_id}: "
                    f"{progress_percent:.1f}% (finished: {is_finished})"
                )
                return True

            abs_book_id = abs_book.get("id")
            if not abs_book_id:
                logger.error("Book ID missing from abs_book")
                return False

            progress_fraction = self.progress_converter.time_to_percentage(
                current_time, duration
            )
            progress_percent = progress_fraction * 100.0

            logger.info(
                f"Syncing progress for user {user_id}, book {abs_book_id}: "
                f"{progress_percent:.1f}% (finished: {is_finished})"
            )

            should_sync, reason = self.pause_detector.should_sync(
                user_id=user_id,
                book_id=abs_book_id,
                current_progress=progress_fraction,
                is_finished=is_finished,
            )

            if not should_sync:
                logger.debug(f"Skipping sync for {abs_book_id}: {reason}")
                return False

            logger.info(f"Sync triggered for {abs_book_id}: {reason}")

            start_date = timestamp_ms_to_date(started_at)
            finish_date = timestamp_ms_to_date(finished_at)

            mapping = await self.mapping_manager.get_or_create_mapping(
                user_id, abs_book, start_date=start_date
            )

            if not mapping:
                logger.warning(
                    f"No mapping found for book: {abs_book.get('title')} "
                    f"(ID: {abs_book_id})"
                )
                return False

            if await self.sync_state_manager.is_duplicate_sync(
                user_id, abs_book_id, progress_fraction
            ):
                logger.debug(f"Skipping duplicate sync for {abs_book_id}")
                return False

            bookwyrm_book_id = int(mapping.bookwyrm_book_id)

            self._get_circuit_breaker(user_id)

            if is_finished:
                success = await self.bookwyrm_syncer.sync_finished(
                    user_id,
                    abs_book_id,
                    bookwyrm_book_id,
                    finish_date=finish_date,
                    start_date=start_date,
                )
            else:
                success = await self.bookwyrm_syncer.sync_progress(
                    user_id,
                    abs_book_id,
                    bookwyrm_book_id,
                    progress_percent,
                    start_date=start_date,
                )

            if not success:
                logger.error(f"Failed to sync progress to BookWyrm for {abs_book_id}")
                return False

            await self.sync_state_manager.update_sync_state(
                user_id, abs_book_id, progress_fraction
            )

            logger.info(
                f"Successfully synced {abs_book_id} to BookWyrm book {bookwyrm_book_id}"
            )

            MetricsInstrumentor.track_sync_attempt(user_id, success=True)
            return True

        except Exception as e:
            logger.error(f"Error syncing progress for {abs_book.get('id')}: {e}")

            MetricsInstrumentor.track_sync_attempt(user_id, success=False)
            return False
        finally:
            duration_seconds = time.time() - start_time
            MetricsInstrumentor.observe_sync_duration(user_id, duration_seconds)

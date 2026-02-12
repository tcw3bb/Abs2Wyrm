"""
Progress synchronization orchestrator.

Coordinates book matching, pause detection, and progress updates
to sync Audiobookshelf listening progress to BookWyrm.
"""

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.client import BookWyrmClient
from src.database.models import BookMapping, SyncState
from src.matching import BookMatcher
from src.monitoring.metrics import MetricsInstrumentor
from src.sync.pause_detector import PauseDetector
from src.sync.progress_converter import ProgressConverter
from src.utils.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError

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
        auto_add_threshold: float = 0.90,
        circuit_breaker_threshold: int = 5,
        circuit_breaker_timeout: float = 60.0,
    ):
        """
        Initialize progress syncer.

        Args:
            bookwyrm_client: BookWyrm API client.
            book_matcher: Book matching service.
            pause_detector: Pause detection service.
            db_session: Database session.
            auto_add_threshold: Minimum confidence for auto-add (default 0.90).
            circuit_breaker_threshold: Failures before opening circuit (default 5).
            circuit_breaker_timeout: Seconds before attempting reset (default 60.0).
        """
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.pause_detector = pause_detector
        self.db_session = db_session
        self.auto_add_threshold = auto_add_threshold
        self.progress_converter = ProgressConverter()

        # Database lock for concurrent operations
        self._db_lock = asyncio.Lock()

        # Error recovery components
        self.circuit_breakers: dict[int, CircuitBreaker] = {}
        self.circuit_breaker_threshold = circuit_breaker_threshold
        self.circuit_breaker_timeout = circuit_breaker_timeout

        # Lazy import to avoid circular dependency
        from src.worker.dead_letter_queue import DeadLetterQueue
        self.dlq = DeadLetterQueue(db_session)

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
            ...     is_finished=False
            ... )
        """
        start_time = time.time()
        try:
            # Extract book ID
            abs_book_id = abs_book.get("id")
            if not abs_book_id:
                logger.error("Book ID missing from abs_book")
                return False

            # 1. Convert progress to percentage (0.0-1.0 for pause detection, 0-100 for BookWyrm)
            progress_fraction = self.progress_converter.time_to_percentage(
                current_time, duration
            )
            progress_percent = progress_fraction * 100.0  # For BookWyrm API

            logger.info(
                f"Syncing progress for user {user_id}, book {abs_book_id}: "
                f"{progress_percent:.1f}% (finished: {is_finished})"
            )

            # 2. Check if we should sync (pause detection expects 0.0-1.0)
            should_sync, reason = self.pause_detector.should_sync(
                user_id=user_id,
                book_id=abs_book_id,
                current_progress=progress_fraction,  # ✅ Pass fraction, not percentage
                is_finished=is_finished,
            )

            if not should_sync:
                logger.debug(f"Skipping sync for {abs_book_id}: {reason}")
                return False

            logger.info(f"Sync triggered for {abs_book_id}: {reason}")

            # 3. Get or create book mapping
            mapping = await self._get_or_create_mapping(user_id, abs_book)

            if not mapping:
                logger.warning(
                    f"No mapping found for book: {abs_book.get('title')} "
                    f"(ID: {abs_book_id})"
                )
                return False

            # 4. Check idempotency (avoid duplicate syncs - uses 0.0-1.0 scale)
            if await self._is_duplicate_sync(user_id, abs_book_id, progress_fraction):
                logger.debug(f"Skipping duplicate sync for {abs_book_id}")
                return False

            # 5. Sync to BookWyrm (expects 0-100)
            bookwyrm_book_id = int(mapping.bookwyrm_book_id)

            if is_finished:
                success = await self._sync_finished(
                    user_id, abs_book_id, bookwyrm_book_id
                )
            else:
                success = await self._sync_progress(
                    user_id, abs_book_id, bookwyrm_book_id, progress_percent
                )

            if not success:
                logger.error(f"Failed to sync progress to BookWyrm for {abs_book_id}")
                return False

            # 6. Update sync state in database (stores 0.0-1.0 scale)
            await self._update_sync_state(user_id, abs_book_id, progress_fraction)

            logger.info(
                f"Successfully synced {abs_book_id} to BookWyrm book {bookwyrm_book_id}"
            )

            # Track successful sync
            MetricsInstrumentor.track_sync_attempt(user_id, success=True)
            return True

        except Exception as e:
            logger.error(f"Error syncing progress for {abs_book.get('id')}: {e}")

            # Track failed sync
            MetricsInstrumentor.track_sync_attempt(user_id, success=False)
            return False
        finally:
            # Record sync duration
            duration_seconds = time.time() - start_time
            MetricsInstrumentor.observe_sync_duration(user_id, duration_seconds)

    async def _get_or_create_mapping(
        self, user_id: int, abs_book: dict[str, Any]
    ) -> Optional[BookMapping]:
        """
        Get existing mapping or create new one via BookMatcher.

        Args:
            user_id: User ID.
            abs_book: Audiobookshelf book metadata.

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
        from src.database.models import User
        stmt_user = select(User).where(User.id == user_id)
        result_user = await self.db_session.execute(stmt_user)
        user = result_user.scalar_one_or_none()

        if not user or not user.auto_add_books:
            logger.info(
                f"Auto-add disabled for user {user_id}, skipping automatic match for {abs_book_id}"
            )
            return None

        # 3. No mapping exists - use BookMatcher to find match
        logger.info(f"No mapping found for {abs_book_id}, attempting to match...")

        match_result = await self.book_matcher.match_book(abs_book)

        if not match_result.success:
            logger.warning(
                f"No match found for: {abs_book.get('title')} (ID: {abs_book_id})"
            )
            return None

        # 4. Check confidence and decide action
        confidence_score = match_result.confidence.score

        if confidence_score >= self.auto_add_threshold:
            # Auto-add with high confidence
            logger.info(
                f"Auto-adding book mapping: {abs_book.get('title')} -> "
                f"{match_result.book_id} (confidence: {confidence_score:.3f})"
            )
            mapping = await self._create_mapping(
                user_id=user_id,
                abs_book_id=abs_book_id,
                bookwyrm_book_id=match_result.book_id,
                confidence_score=confidence_score,
                is_manual=False,
            )

            # Add book to BookWyrm "reading" shelf so progress updates work
            # This must happen before any progress updates, otherwise BookWyrm returns 404
            try:
                await self.bookwyrm_client.add_to_shelf(
                    book_id=match_result.book_id,
                    shelf_name="reading"
                )
                logger.info(
                    f"Added book {match_result.book_id} to 'reading' shelf "
                    f"for user {user_id}"
                )
            except Exception as e:
                # Book might already be on shelf - that's OK, we can still update progress
                logger.warning(
                    f"Failed to add book {match_result.book_id} to shelf "
                    f"(may already exist): {e}"
                )
                # Continue anyway - the mapping is already created

            return mapping

        elif confidence_score >= 0.80:
            # Medium confidence - suggest for manual review
            logger.warning(
                f"Manual review needed for: {abs_book.get('title')} -> "
                f"{match_result.book_id} (confidence: {confidence_score:.3f})"
            )
            return None

        else:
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
        from sqlalchemy.exc import IntegrityError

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
                else:
                    raise  # Re-raise if we can't find the mapping

            except Exception as e:
                await self.db_session.rollback()
                logger.error(f"Error creating mapping: {e}")
                raise

    async def _is_duplicate_sync(
        self, user_id: int, abs_book_id: str, progress: float
    ) -> bool:
        """
        Check if this sync is a duplicate (same progress already synced).

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            progress: Current progress fraction (0.0-1.0).

        Returns:
            True if duplicate sync, False otherwise.
        """
        stmt = select(SyncState).where(
            SyncState.user_id == user_id,
            SyncState.abs_library_item_id == abs_book_id,
        )
        result = await self.db_session.execute(stmt)
        sync_state = result.scalar_one_or_none()

        if not sync_state:
            # No previous sync, not a duplicate
            return False

        # Check if progress is the same (within 0.1% tolerance = 0.001 in 0.0-1.0 scale)
        if sync_state.last_progress is not None:
            progress_diff = abs(sync_state.last_progress - progress)
            if progress_diff < 0.001:
                logger.debug(
                    f"Duplicate sync detected: {abs_book_id} at {progress:.1f}%"
                )
                return True

        return False

    async def _sync_progress(
        self,
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: int,
        progress: float,
    ) -> bool:
        """
        Sync progress to BookWyrm with circuit breaker and retry.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            bookwyrm_book_id: BookWyrm book ID.
            progress: Progress percentage (0.0-100.0).

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Convert to integer percentage (BookWyrm expects 0-100)
            percentage = int(round(progress))
            percentage = max(0, min(100, percentage))  # Clamp to 0-100

            # Get circuit breaker for this user
            circuit_breaker = self._get_circuit_breaker(user_id)

            # Execute with circuit breaker protection
            await circuit_breaker.call(
                self.bookwyrm_client.update_progress,
                book_id=bookwyrm_book_id,
                percentage=percentage,
            )

            logger.info(
                f"Updated BookWyrm book {bookwyrm_book_id} progress to {percentage}%"
            )
            return True

        except CircuitBreakerOpenError as e:
            logger.warning(
                f"Circuit breaker open for user {user_id}, skipping sync: {e}"
            )
            return False

        except Exception as e:
            logger.error(
                f"Error updating progress for BookWyrm book {bookwyrm_book_id}: {e}"
            )

            # Add to dead letter queue after all retries exhausted
            try:
                await self.dlq.add_failed_sync(
                    user_id=user_id,
                    abs_library_item_id=abs_book_id,
                    bookwyrm_book_id=str(bookwyrm_book_id),
                    error_message=str(e),
                    error_type=type(e).__name__,
                )
            except Exception as dlq_error:
                logger.error(f"Failed to add to dead letter queue: {dlq_error}")

            return False

    async def _sync_finished(
        self,
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: int,
    ) -> bool:
        """
        Mark book as finished in BookWyrm with circuit breaker and retry.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            bookwyrm_book_id: BookWyrm book ID.

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Get circuit breaker for this user
            circuit_breaker = self._get_circuit_breaker(user_id)

            # Execute with circuit breaker protection
            await circuit_breaker.call(
                self.bookwyrm_client.mark_finished,
                book_id=bookwyrm_book_id,
            )

            logger.info(f"Marked BookWyrm book {bookwyrm_book_id} as finished")
            return True

        except CircuitBreakerOpenError as e:
            logger.warning(
                f"Circuit breaker open for user {user_id}, skipping sync: {e}"
            )
            return False

        except Exception as e:
            logger.error(
                f"Error marking BookWyrm book {bookwyrm_book_id} as finished: {e}"
            )

            # Add to dead letter queue after all retries exhausted
            try:
                await self.dlq.add_failed_sync(
                    user_id=user_id,
                    abs_library_item_id=abs_book_id,
                    bookwyrm_book_id=str(bookwyrm_book_id),
                    error_message=str(e),
                    error_type=type(e).__name__,
                )
            except Exception as dlq_error:
                logger.error(f"Failed to add to dead letter queue: {dlq_error}")

            return False

    async def _update_sync_state(
        self, user_id: int, abs_book_id: str, progress: float
    ) -> None:
        """
        Update sync state in database.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            progress: Current progress fraction (0.0-1.0).
        """
        from sqlalchemy.exc import IntegrityError, InvalidRequestError

        async with self._db_lock:
            try:
                # Get existing sync state
                stmt = select(SyncState).where(
                    SyncState.user_id == user_id,
                    SyncState.abs_library_item_id == abs_book_id,
                )
                result = await self.db_session.execute(stmt)
                sync_state = result.scalar_one_or_none()

                if sync_state:
                    # Update existing state
                    sync_state.last_progress = progress
                    sync_state.last_sync_time = datetime.utcnow()
                    sync_state.sync_count += 1

                    logger.debug(
                        f"Updated sync state for {abs_book_id}: "
                        f"progress={progress:.1f}%, count={sync_state.sync_count}"
                    )
                else:
                    # Create new sync state
                    sync_state = SyncState(
                        user_id=user_id,
                        abs_library_item_id=abs_book_id,
                        last_progress=progress,
                        last_sync_time=datetime.utcnow(),
                        sync_count=1,
                    )
                    self.db_session.add(sync_state)

                    logger.debug(f"Created new sync state for {abs_book_id}")

                await self.db_session.commit()

            except (IntegrityError, InvalidRequestError) as e:
                # Handle concurrent creation or transaction state issues
                await self.db_session.rollback()
                logger.debug(
                    f"Concurrent sync state update for {abs_book_id}, retrying: {e}"
                )

                # Retry the update after rollback
                try:
                    stmt = select(SyncState).where(
                        SyncState.user_id == user_id,
                        SyncState.abs_library_item_id == abs_book_id,
                    )
                    result = await self.db_session.execute(stmt)
                    sync_state = result.scalar_one_or_none()

                    if sync_state:
                        sync_state.last_progress = progress
                        sync_state.last_sync_time = datetime.utcnow()
                        sync_state.sync_count += 1
                        await self.db_session.commit()
                    else:
                        logger.warning(
                            f"Sync state disappeared after rollback for {abs_book_id}"
                        )

                except Exception as retry_error:
                    await self.db_session.rollback()
                    logger.error(
                        f"Error retrying sync state update for {abs_book_id}: {retry_error}"
                    )

            except Exception as e:
                await self.db_session.rollback()
                logger.error(f"Error updating sync state for {abs_book_id}: {e}")
                # Don't fail the sync if state update fails

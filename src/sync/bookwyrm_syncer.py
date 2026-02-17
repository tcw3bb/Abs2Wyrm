"""
BookWyrm synchronization operations.

Handles actual progress and finish status updates to BookWyrm API.
"""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.client import BookWyrmClient
from src.utils.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError

logger = logging.getLogger(__name__)


class BookWyrmSyncer:
    """
    Handles BookWyrm API synchronization operations.

    Coordinates the following operations:
    1. Update reading progress in BookWyrm
    2. Mark books as finished in BookWyrm
    3. Circuit breaker protection for API calls
    4. Dead letter queue for failed operations
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        db_session: AsyncSession,
        circuit_breakers: dict[int, CircuitBreaker],
    ):
        """
        Initialize BookWyrm syncer.

        Args:
            bookwyrm_client: BookWyrm API client.
            db_session: Database session.
            circuit_breakers: Per-user circuit breakers.
        """
        self.bookwyrm_client = bookwyrm_client
        self.db_session = db_session
        self.circuit_breakers = circuit_breakers

        # Lazy import to avoid circular dependency
        from src.worker.dead_letter_queue import DeadLetterQueue

        self.dlq = DeadLetterQueue(db_session)

    async def sync_progress(
        self,
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: int,
        progress: float,
        start_date: str | None = None,
    ) -> bool:
        """
        Sync progress to BookWyrm with circuit breaker and retry.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            bookwyrm_book_id: BookWyrm book ID.
            progress: Progress percentage (0.0-100.0).
            start_date: Optional start date in YYYY-MM-DD format.

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Convert to integer percentage (BookWyrm expects 0-100)
            percentage = int(round(progress))
            percentage = max(0, min(100, percentage))  # Clamp to 0-100

            # Get circuit breaker for this user
            circuit_breaker = self.circuit_breakers.get(user_id)
            if not circuit_breaker:
                logger.error(f"No circuit breaker found for user {user_id}")
                return False

            # Execute with circuit breaker protection
            # Note: update_progress() doesn't need start_date (only used when adding to shelf)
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

    async def sync_finished(
        self,
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: int,
        finish_date: str | None = None,
        start_date: str | None = None,
    ) -> bool:
        """
        Mark book as finished in BookWyrm with circuit breaker and retry.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            bookwyrm_book_id: BookWyrm book ID.
            finish_date: Optional finish date in YYYY-MM-DD format.
            start_date: Optional start date in YYYY-MM-DD format (needed if book skipped "reading" state).

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Get circuit breaker for this user
            circuit_breaker = self.circuit_breakers.get(user_id)
            if not circuit_breaker:
                logger.error(f"No circuit breaker found for user {user_id}")
                return False

            # Execute with circuit breaker protection
            await circuit_breaker.call(
                self.bookwyrm_client.mark_finished,
                book_id=bookwyrm_book_id,
                finish_date=finish_date,
                start_date=start_date,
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

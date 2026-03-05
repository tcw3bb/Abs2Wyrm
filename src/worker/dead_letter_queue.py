"""
Dead letter queue for failed sync operations.

Manages persistence and retry of failed sync attempts.
"""

import logging
import warnings
from datetime import datetime
from typing import Any, cast

from sqlalchemy import select

warnings.filterwarnings("ignore", category=DeprecationWarning, module="datetime")
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import FailedSync

logger = logging.getLogger(__name__)


class DeadLetterQueue:
    """
    Manages failed sync operations.

    Persists failed syncs to database and provides retry mechanism.
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize dead letter queue.

        Args:
            db_session: Database session for persistence.
        """
        self.db_session = db_session

    async def add_failed_sync(
        self,
        user_id: int,
        abs_library_item_id: str,
        error_message: str,
        error_type: str,
        bookwyrm_book_id: str | None = None,
    ) -> FailedSync:
        """
        Record a failed sync operation.

        Args:
            user_id: User ID.
            abs_library_item_id: Audiobookshelf library item ID.
            error_message: Error message from exception.
            error_type: Exception type name (e.g., "NetworkError").
            bookwyrm_book_id: Optional BookWyrm book ID if known.

        Returns:
            Created FailedSync record.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> failed = await dlq.add_failed_sync(
            ...     user_id=1,
            ...     abs_library_item_id="abs_123",
            ...     error_message="Connection timeout",
            ...     error_type="TimeoutError",
            ...     bookwyrm_book_id="456"
            ... )
        """
        failed_sync = FailedSync(
            user_id=user_id,
            abs_library_item_id=abs_library_item_id,
            bookwyrm_book_id=bookwyrm_book_id,
            error_message=error_message,
            error_type=error_type,
            retry_count=0,
            last_attempt=datetime.utcnow(),
        )

        self.db_session.add(failed_sync)
        await self.db_session.commit()
        await self.db_session.refresh(failed_sync)

        logger.warning(
            f"Added to dead letter queue: user={user_id}, "
            f"book={abs_library_item_id}, error={error_type}"
        )

        return failed_sync

    async def get_pending_retries(
        self, limit: int = 10, max_retry_count: int = 5
    ) -> list[FailedSync]:
        """
        Get failed syncs ready for retry.

        Retrieves unresolved failed syncs that haven't exceeded max retry count,
        ordered by last attempt time (oldest first).

        Args:
            limit: Maximum number of records to return (default 10).
            max_retry_count: Maximum retry count to include (default 5).

        Returns:
            List of FailedSync records ready for retry.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> pending = await dlq.get_pending_retries(limit=5)
            >>> for failed in pending:
            ...     # Attempt retry
            ...     await retry_sync(failed)
        """
        stmt = (
            select(FailedSync)
            .where(FailedSync.resolved.is_(False))
            .where(FailedSync.retry_count < max_retry_count)
            .order_by(FailedSync.last_attempt)
            .limit(limit)
        )

        result = await self.db_session.execute(stmt)
        failed_syncs = result.scalars().all()

        logger.debug(
            f"Found {len(failed_syncs)} failed syncs ready for retry "
            f"(limit={limit}, max_retries={max_retry_count})"
        )

        return list(failed_syncs)

    async def increment_retry_count(self, failed_sync_id: int) -> None:
        """
        Increment retry count for a failed sync.

        Updates retry_count and last_attempt timestamp.

        Args:
            failed_sync_id: ID of the FailedSync record.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> await dlq.increment_retry_count(failed_sync_id=123)
        """
        stmt = select(FailedSync).where(FailedSync.id == failed_sync_id)
        result = await self.db_session.execute(stmt)
        failed_sync = result.scalar_one_or_none()

        if failed_sync:
            retry_count = cast(int, failed_sync.retry_count)
            cast(Any, failed_sync).retry_count = retry_count + 1
            cast(Any, failed_sync).last_attempt = datetime.utcnow()
            await self.db_session.commit()

            logger.debug(
                f"Incremented retry count for failed_sync {failed_sync_id}: "
                f"retry_count={failed_sync.retry_count}"
            )

    async def mark_resolved(self, failed_sync_id: int) -> None:
        """
        Mark a failed sync as resolved.

        Sets resolved=True and resolved_at timestamp.

        Args:
            failed_sync_id: ID of the FailedSync record.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> await dlq.mark_resolved(failed_sync_id=123)
        """
        stmt = select(FailedSync).where(FailedSync.id == failed_sync_id)
        result = await self.db_session.execute(stmt)
        failed_sync = result.scalar_one_or_none()

        if failed_sync:
            cast(Any, failed_sync).resolved = True
            cast(Any, failed_sync).resolved_at = datetime.utcnow()
            await self.db_session.commit()

            logger.info(
                f"Marked failed_sync {failed_sync_id} as resolved "
                f"(after {failed_sync.retry_count} retries)"
            )

    async def get_failed_sync(self, failed_sync_id: int) -> FailedSync | None:
        """
        Get a specific failed sync record.

        Args:
            failed_sync_id: ID of the FailedSync record.

        Returns:
            FailedSync record if found, None otherwise.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> failed = await dlq.get_failed_sync(failed_sync_id=123)
            >>> if failed:
            ...     print(f"Error: {failed.error_message}")
        """
        stmt = select(FailedSync).where(FailedSync.id == failed_sync_id)
        result = await self.db_session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_failed_syncs(
        self,
        user_id: int | None = None,
        resolved: bool | None = None,
        limit: int = 100,
    ) -> list[FailedSync]:
        """
        Get all failed syncs with optional filtering.

        Args:
            user_id: Optional filter by user ID.
            resolved: Optional filter by resolved status.
            limit: Maximum number of records to return (default 100).

        Returns:
            List of FailedSync records.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> # Get all unresolved failures for user 1
            >>> failures = await dlq.get_all_failed_syncs(user_id=1, resolved=False)
        """
        stmt = select(FailedSync)

        if user_id is not None:
            stmt = stmt.where(FailedSync.user_id == user_id)

        if resolved is not None:
            stmt = stmt.where(FailedSync.resolved == resolved)

        stmt = stmt.order_by(FailedSync.created_at.desc()).limit(limit)

        result = await self.db_session.execute(stmt)
        failed_syncs = result.scalars().all()

        logger.debug(
            f"Retrieved {len(failed_syncs)} failed syncs "
            f"(user_id={user_id}, resolved={resolved}, limit={limit})"
        )

        return list(failed_syncs)

    async def count_failed_syncs(
        self,
        user_id: int | None = None,
        resolved: bool | None = None,
    ) -> int:
        """
        Count failed syncs with optional filtering.

        Args:
            user_id: Optional filter by user ID.
            resolved: Optional filter by resolved status.

        Returns:
            Count of matching failed syncs.

        Example:
            >>> dlq = DeadLetterQueue(session)
            >>> unresolved_count = await dlq.count_failed_syncs(resolved=False)
            >>> print(f"Unresolved failures: {unresolved_count}")
        """
        from sqlalchemy import func

        stmt = select(func.count(FailedSync.id))

        if user_id is not None:
            stmt = stmt.where(FailedSync.user_id == user_id)

        if resolved is not None:
            stmt = stmt.where(FailedSync.resolved == resolved)

        result = await self.db_session.execute(stmt)
        count = result.scalar_one()

        logger.debug(
            f"Counted {count} failed syncs (user_id={user_id}, resolved={resolved})"
        )

        return count

"""
Sync state tracking and management.

Handles tracking of synchronization state and duplicate detection.
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession

from src.constants import DUPLICATE_PROGRESS_TOLERANCE
from src.database.models import SyncState

logger = logging.getLogger(__name__)


class SyncStateManager:
    """
    Manages sync state tracking and duplicate detection.

    Coordinates the following operations:
    1. Check for duplicate syncs
    2. Update sync state after successful sync
    3. Track sync count and last sync time
    """

    def __init__(self, db_session: AsyncSession):
        """
        Initialize sync state manager.

        Args:
            db_session: Database session.
        """
        self.db_session = db_session

        # Database lock for concurrent operations
        self._db_lock = asyncio.Lock()

    async def is_duplicate_sync(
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
            last_progress = cast(float, sync_state.last_progress)
            progress_diff = abs(last_progress - progress)
            if progress_diff < DUPLICATE_PROGRESS_TOLERANCE:
                logger.debug(
                    f"Duplicate sync detected: {abs_book_id} at {progress:.1f}%"
                )
                return True

        return False

    async def update_sync_state(
        self, user_id: int, abs_book_id: str, progress: float
    ) -> None:
        """
        Update sync state in database.

        Args:
            user_id: User ID.
            abs_book_id: Audiobookshelf library item ID.
            progress: Current progress fraction (0.0-1.0).
        """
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
                    cast(Any, sync_state).last_progress = progress
                    cast(Any, sync_state).last_sync_time = datetime.now(UTC)
                    sync_count = cast(int, sync_state.sync_count)
                    cast(Any, sync_state).sync_count = sync_count + 1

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
                        last_sync_time=datetime.now(UTC),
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
                        cast(Any, sync_state).last_progress = progress
                        cast(Any, sync_state).last_sync_time = datetime.now(
                            UTC
                        )
                        sync_count = cast(int, sync_state.sync_count)
                        cast(Any, sync_state).sync_count = sync_count + 1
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

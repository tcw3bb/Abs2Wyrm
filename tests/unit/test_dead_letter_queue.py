"""
Unit tests for dead letter queue implementation.

Tests failed sync persistence, retry logic, and queue management.
"""

from datetime import datetime

import pytest
from sqlalchemy import select

from src.database.models import FailedSync, User
from src.worker.dead_letter_queue import DeadLetterQueue


class TestDeadLetterQueue:
    """Test suite for DeadLetterQueue class."""

    @pytest.fixture
    async def test_user(self, db_session):
        """Create test user."""
        user = User(
            username="test_user",
            abs_password=b"encrypted_password",
            bookwyrm_username="test_bookwyrm",
            bookwyrm_password=b"encrypted_password",
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)
        return user

    @pytest.fixture
    async def dlq(self, db_session):
        """Create DeadLetterQueue instance."""
        return DeadLetterQueue(db_session)

    @pytest.mark.asyncio
    async def test_add_failed_sync(self, dlq, test_user, db_session):
        """Test adding a failed sync to the queue."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Connection timeout",
            error_type="TimeoutError",
            bookwyrm_book_id="456",
        )

        assert failed.id is not None
        assert failed.user_id == test_user.id
        assert failed.abs_library_item_id == "abs_123"
        assert failed.error_message == "Connection timeout"
        assert failed.error_type == "TimeoutError"
        assert failed.bookwyrm_book_id == "456"
        assert failed.retry_count == 0
        assert failed.resolved is False
        assert failed.resolved_at is None
        assert isinstance(failed.last_attempt, datetime)

    @pytest.mark.asyncio
    async def test_add_failed_sync_without_bookwyrm_id(self, dlq, test_user):
        """Test adding failed sync without BookWyrm book ID."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_456",
            error_message="Book not found",
            error_type="NotFoundError",
        )

        assert failed.bookwyrm_book_id is None
        assert failed.abs_library_item_id == "abs_456"

    @pytest.mark.asyncio
    async def test_get_pending_retries(self, dlq, test_user, db_session):
        """Test retrieving pending retries."""
        # Add multiple failed syncs
        failed1 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_1",
            error_message="Error 1",
            error_type="NetworkError",
        )

        failed2 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_2",
            error_message="Error 2",
            error_type="TimeoutError",
        )

        # Add a resolved sync (should not be returned)
        failed3 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_3",
            error_message="Error 3",
            error_type="NetworkError",
        )
        await dlq.mark_resolved(failed3.id)

        # Add a sync with max retries (should not be returned)
        failed4 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_4",
            error_message="Error 4",
            error_type="NetworkError",
        )
        # Manually set retry_count to max
        stmt = select(FailedSync).where(FailedSync.id == failed4.id)
        result = await db_session.execute(stmt)
        failed_sync = result.scalar_one()
        failed_sync.retry_count = 5
        await db_session.commit()

        # Get pending retries
        pending = await dlq.get_pending_retries(limit=10, max_retry_count=5)

        # Should return only failed1 and failed2
        assert len(pending) == 2
        pending_ids = [f.id for f in pending]
        assert failed1.id in pending_ids
        assert failed2.id in pending_ids
        assert failed3.id not in pending_ids  # Resolved
        assert failed4.id not in pending_ids  # Max retries

    @pytest.mark.asyncio
    async def test_get_pending_retries_respects_limit(self, dlq, test_user):
        """Test that get_pending_retries respects limit parameter."""
        # Add 5 failed syncs
        for i in range(5):
            await dlq.add_failed_sync(
                user_id=test_user.id,
                abs_library_item_id=f"abs_{i}",
                error_message=f"Error {i}",
                error_type="NetworkError",
            )

        # Request only 3
        pending = await dlq.get_pending_retries(limit=3)

        assert len(pending) == 3

    @pytest.mark.asyncio
    async def test_increment_retry_count(self, dlq, test_user, db_session):
        """Test incrementing retry count."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Error",
            error_type="NetworkError",
        )

        assert failed.retry_count == 0
        initial_attempt_time = failed.last_attempt

        # Increment retry count
        await dlq.increment_retry_count(failed.id)

        # Refresh to get updated data
        stmt = select(FailedSync).where(FailedSync.id == failed.id)
        result = await db_session.execute(stmt)
        updated = result.scalar_one()

        assert updated.retry_count == 1
        assert updated.last_attempt > initial_attempt_time

    @pytest.mark.asyncio
    async def test_increment_retry_count_multiple_times(
        self, dlq, test_user, db_session
    ):
        """Test incrementing retry count multiple times."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Error",
            error_type="NetworkError",
        )

        # Increment 3 times
        for i in range(3):
            await dlq.increment_retry_count(failed.id)

        # Check final count
        stmt = select(FailedSync).where(FailedSync.id == failed.id)
        result = await db_session.execute(stmt)
        updated = result.scalar_one()

        assert updated.retry_count == 3

    @pytest.mark.asyncio
    async def test_mark_resolved(self, dlq, test_user, db_session):
        """Test marking a failed sync as resolved."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Error",
            error_type="NetworkError",
        )

        assert failed.resolved is False
        assert failed.resolved_at is None

        # Mark as resolved
        await dlq.mark_resolved(failed.id)

        # Refresh to get updated data
        stmt = select(FailedSync).where(FailedSync.id == failed.id)
        result = await db_session.execute(stmt)
        updated = result.scalar_one()

        assert updated.resolved is True
        assert isinstance(updated.resolved_at, datetime)

    @pytest.mark.asyncio
    async def test_get_failed_sync(self, dlq, test_user):
        """Test retrieving a specific failed sync."""
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Error",
            error_type="NetworkError",
        )

        # Retrieve by ID
        retrieved = await dlq.get_failed_sync(failed.id)

        assert retrieved is not None
        assert retrieved.id == failed.id
        assert retrieved.abs_library_item_id == "abs_123"

    @pytest.mark.asyncio
    async def test_get_failed_sync_not_found(self, dlq):
        """Test retrieving non-existent failed sync."""
        retrieved = await dlq.get_failed_sync(99999)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_get_all_failed_syncs_no_filter(self, dlq, test_user):
        """Test getting all failed syncs without filtering."""
        # Add 3 failed syncs
        for i in range(3):
            await dlq.add_failed_sync(
                user_id=test_user.id,
                abs_library_item_id=f"abs_{i}",
                error_message=f"Error {i}",
                error_type="NetworkError",
            )

        all_failed = await dlq.get_all_failed_syncs()

        assert len(all_failed) == 3

    @pytest.mark.asyncio
    async def test_get_all_failed_syncs_filter_by_user(self, dlq, db_session):
        """Test filtering failed syncs by user ID."""
        # Create two users
        user1 = User(
            username="user1",
            abs_password=b"pass1",
            bookwyrm_username="bw_user1",
            bookwyrm_password=b"pass1",
        )
        user2 = User(
            username="user2",
            abs_password=b"pass2",
            bookwyrm_username="bw_user2",
            bookwyrm_password=b"pass2",
        )
        db_session.add(user1)
        db_session.add(user2)
        await db_session.commit()
        await db_session.refresh(user1)
        await db_session.refresh(user2)

        # Add failed syncs for each user
        await dlq.add_failed_sync(
            user_id=user1.id,
            abs_library_item_id="abs_1",
            error_message="Error 1",
            error_type="NetworkError",
        )
        await dlq.add_failed_sync(
            user_id=user2.id,
            abs_library_item_id="abs_2",
            error_message="Error 2",
            error_type="NetworkError",
        )

        # Get syncs for user1 only
        user1_syncs = await dlq.get_all_failed_syncs(user_id=user1.id)

        assert len(user1_syncs) == 1
        assert user1_syncs[0].user_id == user1.id

    @pytest.mark.asyncio
    async def test_get_all_failed_syncs_filter_by_resolved(self, dlq, test_user):
        """Test filtering failed syncs by resolved status."""
        # Add 2 unresolved and 1 resolved
        failed1 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_1",
            error_message="Error 1",
            error_type="NetworkError",
        )
        failed2 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_2",
            error_message="Error 2",
            error_type="NetworkError",
        )
        failed3 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_3",
            error_message="Error 3",
            error_type="NetworkError",
        )
        await dlq.mark_resolved(failed3.id)

        # Get only unresolved
        unresolved = await dlq.get_all_failed_syncs(resolved=False)
        assert len(unresolved) == 2

        # Get only resolved
        resolved = await dlq.get_all_failed_syncs(resolved=True)
        assert len(resolved) == 1
        assert resolved[0].id == failed3.id

    @pytest.mark.asyncio
    async def test_count_failed_syncs(self, dlq, test_user):
        """Test counting failed syncs."""
        # Add 3 failed syncs
        for i in range(3):
            await dlq.add_failed_sync(
                user_id=test_user.id,
                abs_library_item_id=f"abs_{i}",
                error_message=f"Error {i}",
                error_type="NetworkError",
            )

        count = await dlq.count_failed_syncs()
        assert count == 3

    @pytest.mark.asyncio
    async def test_count_failed_syncs_filter_by_resolved(self, dlq, test_user):
        """Test counting failed syncs filtered by resolved status."""
        # Add 2 unresolved and 1 resolved
        failed1 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_1",
            error_message="Error 1",
            error_type="NetworkError",
        )
        failed2 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_2",
            error_message="Error 2",
            error_type="NetworkError",
        )
        failed3 = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_3",
            error_message="Error 3",
            error_type="NetworkError",
        )
        await dlq.mark_resolved(failed3.id)

        unresolved_count = await dlq.count_failed_syncs(resolved=False)
        assert unresolved_count == 2

        resolved_count = await dlq.count_failed_syncs(resolved=True)
        assert resolved_count == 1

    @pytest.mark.asyncio
    async def test_retry_count_limit(self, dlq, test_user, db_session):
        """Test that failed syncs with max retries are excluded."""
        # Add a failed sync and increment to max retries
        failed = await dlq.add_failed_sync(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            error_message="Error",
            error_type="NetworkError",
        )

        # Increment to max retries (5)
        for _ in range(5):
            await dlq.increment_retry_count(failed.id)

        # Should not be in pending retries
        pending = await dlq.get_pending_retries(max_retry_count=5)
        assert len(pending) == 0

        # But should still be in all failed syncs
        all_failed = await dlq.get_all_failed_syncs(resolved=False)
        assert len(all_failed) == 1

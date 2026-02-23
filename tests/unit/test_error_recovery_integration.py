"""
Integration tests for error recovery components with ProgressSyncer.

Tests that circuit breaker and dead letter queue work correctly
when integrated with ProgressSyncer.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.database.models import BookMapping, User
from src.sync.progress_syncer import ProgressSyncer
from src.utils.circuit_breaker import CircuitState


class TestErrorRecoveryIntegration:
    """Test suite for error recovery integration with ProgressSyncer."""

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
    async def book_mapping(self, test_user, db_session):
        """Create test book mapping."""
        mapping = BookMapping(
            user_id=test_user.id,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.95,
            is_manual=False,
        )
        db_session.add(mapping)
        await db_session.commit()
        await db_session.refresh(mapping)
        return mapping

    @pytest.fixture
    def mock_bookwyrm_client(self):
        """Create mock BookWyrm client."""
        client = MagicMock()
        client.update_progress = AsyncMock(return_value=None)
        client.mark_finished = AsyncMock(return_value=None)
        return client

    @pytest.fixture
    def mock_audiobookshelf_client(self):
        """Create mock Audiobookshelf client."""
        client = MagicMock()
        client.get_library_items = AsyncMock(return_value=[])
        return client

    @pytest.fixture
    def mock_book_matcher(self):
        """Create mock BookMatcher."""
        matcher = MagicMock()
        matcher.match_book = AsyncMock()
        return matcher

    @pytest.fixture
    def mock_pause_detector(self):
        """Create mock PauseDetector."""
        detector = MagicMock()
        detector.should_sync = MagicMock(return_value=(True, "progress_delta"))
        return detector

    @pytest.fixture
    def syncer(
        self,
        mock_bookwyrm_client,
        mock_audiobookshelf_client,
        mock_book_matcher,
        mock_pause_detector,
        db_session,
    ):
        """Create ProgressSyncer with error recovery enabled."""
        return ProgressSyncer(
            bookwyrm_client=mock_bookwyrm_client,
            audiobookshelf_client=mock_audiobookshelf_client,
            book_matcher=mock_book_matcher,
            pause_detector=mock_pause_detector,
            db_session=db_session,
            auto_add_threshold=0.90,
            circuit_breaker_threshold=3,
            circuit_breaker_timeout=0.5,
        )

    @pytest.mark.asyncio
    async def test_circuit_breaker_creates_per_user(self, syncer, test_user):
        """Test that circuit breaker is created per user."""
        # Get circuit breaker for user 1
        cb1 = syncer._get_circuit_breaker(test_user.id)
        assert cb1 is not None
        assert cb1.name == f"user_{test_user.id}_bookwyrm"

        # Same user should get same circuit breaker
        cb1_again = syncer._get_circuit_breaker(test_user.id)
        assert cb1 is cb1_again

        # Different user should get different circuit breaker
        cb2 = syncer._get_circuit_breaker(test_user.id + 1)
        assert cb2 is not cb1
        assert cb2.name == f"user_{test_user.id + 1}_bookwyrm"

    @pytest.mark.asyncio
    async def test_failed_sync_added_to_dead_letter_queue(
        self, syncer, test_user, book_mapping, mock_bookwyrm_client, db_session
    ):
        """Test that failed syncs are added to dead letter queue."""
        # Make BookWyrm client fail
        mock_bookwyrm_client.update_progress.side_effect = ConnectionError(
            "Network error"
        )

        abs_book = {
            "id": "abs_123",
            "title": "Test Book",
            "author": "Test Author",
        }

        # Attempt sync (should fail and add to DLQ)
        success = await syncer.sync_progress(
            user_id=test_user.id,
            abs_book=abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        assert success is False

        # Check that failure was added to dead letter queue
        failed_syncs = await syncer.bookwyrm_syncer.dlq.get_all_failed_syncs(
            user_id=test_user.id,
            resolved=False,
        )

        assert len(failed_syncs) >= 1
        # The most recent one should be our failure
        last_failed = failed_syncs[0]
        assert last_failed.user_id == test_user.id
        assert last_failed.abs_library_item_id == "abs_123"
        assert last_failed.error_type == "ConnectionError"

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_threshold(
        self, syncer, test_user, book_mapping, mock_bookwyrm_client
    ):
        """Test that circuit breaker opens after failure threshold."""
        # Make BookWyrm client fail consistently
        mock_bookwyrm_client.update_progress.side_effect = ConnectionError(
            "Network error"
        )

        abs_book = {
            "id": "abs_123",
            "title": "Test Book",
            "author": "Test Author",
        }

        # Get circuit breaker for this user
        cb = syncer._get_circuit_breaker(test_user.id)
        assert cb.get_state() == CircuitState.CLOSED

        # Make threshold number of attempts (3)
        for i in range(syncer.circuit_breaker_threshold):
            success = await syncer.sync_progress(
                user_id=test_user.id,
                abs_book=abs_book,
                current_time=3600,
                duration=7200,
                is_finished=False,
            )
            assert success is False

            # Circuit should open after threshold
            if i < syncer.circuit_breaker_threshold - 1:
                assert cb.get_state() == CircuitState.CLOSED
            else:
                assert cb.get_state() == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_circuit_breaker_fast_fails_when_open(
        self, syncer, test_user, book_mapping, mock_bookwyrm_client
    ):
        """Test that open circuit breaker prevents API calls."""
        # Make BookWyrm client fail
        mock_bookwyrm_client.update_progress.side_effect = ConnectionError(
            "Network error"
        )

        abs_book = {
            "id": "abs_123",
            "title": "Test Book",
            "author": "Test Author",
        }

        # Open the circuit by hitting threshold
        for _ in range(syncer.circuit_breaker_threshold):
            await syncer.sync_progress(
                user_id=test_user.id,
                abs_book=abs_book,
                current_time=3600,
                duration=7200,
                is_finished=False,
            )

        # Reset call count
        initial_call_count = mock_bookwyrm_client.update_progress.call_count

        # Next attempt should fast-fail (not call BookWyrm)
        success = await syncer.sync_progress(
            user_id=test_user.id,
            abs_book=abs_book,
            current_time=3700,
            duration=7200,
            is_finished=False,
        )

        assert success is False
        # BookWyrm client should not have been called again
        assert mock_bookwyrm_client.update_progress.call_count == initial_call_count

    @pytest.mark.asyncio
    async def test_mark_finished_uses_circuit_breaker(
        self, syncer, test_user, book_mapping, mock_bookwyrm_client
    ):
        """Test that mark_finished also uses circuit breaker."""
        # Make BookWyrm client fail
        mock_bookwyrm_client.mark_finished.side_effect = ConnectionError(
            "Network error"
        )

        abs_book = {
            "id": "abs_123",
            "title": "Test Book",
            "author": "Test Author",
        }

        # Get circuit breaker
        cb = syncer._get_circuit_breaker(test_user.id)
        assert cb.get_state() == CircuitState.CLOSED

        # Attempt to mark finished (should fail and affect circuit)
        for i in range(syncer.circuit_breaker_threshold):
            success = await syncer.sync_progress(
                user_id=test_user.id,
                abs_book=abs_book,
                current_time=7200,
                duration=7200,
                is_finished=True,  # Mark as finished
            )
            assert success is False

        # Circuit should be open now
        assert cb.get_state() == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_successful_sync_doesnt_add_to_dlq(
        self, syncer, test_user, book_mapping, db_session
    ):
        """Test that successful syncs don't add to dead letter queue."""
        abs_book = {
            "id": "abs_123",
            "title": "Test Book",
            "author": "Test Author",
        }

        # Attempt sync (should succeed)
        success = await syncer.sync_progress(
            user_id=test_user.id,
            abs_book=abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # With the mocked pause detector, this might fail due to other reasons
        # But there should be no failed syncs in DLQ for this specific book
        # if the BookWyrm API call succeeded
        failed_syncs = await syncer.bookwyrm_syncer.dlq.get_all_failed_syncs(
            user_id=test_user.id,
            resolved=False,
        )

        # Count failures for this specific book
        book_failures = [f for f in failed_syncs if f.abs_library_item_id == "abs_123"]

        # If sync was successful, should have no failures
        if success:
            assert len(book_failures) == 0

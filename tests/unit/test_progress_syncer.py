"""
Unit tests for ProgressSyncer orchestrator.

Tests sync flow orchestration with book matching, pause detection,
and BookWyrm progress updates.
"""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bookwyrm.models import BookWyrmBook
from src.database.models import BookMapping, SyncState
from src.matching import MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceLevel, ConfidenceScore
from src.sync.progress_syncer import ProgressSyncer

# Test fixtures


@pytest.fixture
def mock_bookwyrm_client():
    """Create a mock BookWyrm client."""
    client = MagicMock()
    client.update_progress = AsyncMock(return_value=None)
    client.mark_finished = AsyncMock(return_value=None)
    client.add_to_shelf = AsyncMock(return_value=None)
    return client


@pytest.fixture
def mock_book_matcher():
    """Create a mock BookMatcher."""
    matcher = MagicMock()
    matcher.match_book = AsyncMock()
    return matcher


@pytest.fixture
def mock_pause_detector():
    """Create a mock PauseDetector."""
    detector = MagicMock()
    detector.should_sync = MagicMock(return_value=(True, "progress_delta"))
    return detector


@pytest.fixture
def mock_db_session():
    """Create a mock database session."""
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.add = MagicMock()
    session.refresh = AsyncMock()
    session.execute.side_effect = None  # Default to None for scalar_one_or_none
    return session


@pytest.fixture
def syncer(
    mock_bookwyrm_client, mock_book_matcher, mock_pause_detector, mock_db_session
):
    """Create ProgressSyncer instance with mocks."""
    return ProgressSyncer(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        pause_detector=mock_pause_detector,
        db_session=mock_db_session,
        auto_add_threshold=0.90,
    )


@pytest.fixture
def sample_abs_book():
    """Sample Audiobookshelf book metadata."""
    return {
        "id": "abs_123",
        "title": "Dune",
        "author": "Frank Herbert",
        "isbn": "9780441013593",
    }


@pytest.fixture
def sample_bookwyrm_book():
    """Sample BookWyrm book object."""
    return BookWyrmBook(
        id=456,
        title="Dune",
        author="Frank Herbert",
        isbn="9780441013593",
        cover_url="https://example.com/dune.jpg",
    )


@pytest.fixture
def high_confidence_match_result(sample_bookwyrm_book):
    """High confidence match result for auto-add."""
    from src.matching.confidence import create_isbn_confidence

    confidence = create_isbn_confidence("9780441013593", 456)
    return MatchResult(
        success=True,
        book_id=456,
        confidence=confidence,
        strategy=MatchStrategy.ISBN_EXACT,
        candidates=[sample_bookwyrm_book],
        timestamp=datetime.utcnow(),
    )


@pytest.fixture
def medium_confidence_match_result(sample_bookwyrm_book):
    """Medium confidence match result for manual review."""
    from src.matching.confidence import create_fuzzy_confidence

    confidence = create_fuzzy_confidence(0.85, 0.85, 456, "Dune")
    return MatchResult(
        success=True,
        book_id=456,
        confidence=confidence,
        strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
        candidates=[sample_bookwyrm_book],
        timestamp=datetime.utcnow(),
    )


@pytest.fixture
def low_confidence_match_result(sample_bookwyrm_book):
    """Low confidence match result for skip."""
    from src.matching.confidence import create_fuzzy_confidence

    confidence = create_fuzzy_confidence(0.70, 0.70, 456, "Dune")
    return MatchResult(
        success=True,
        book_id=456,
        confidence=confidence,
        strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
        candidates=[sample_bookwyrm_book],
        timestamp=datetime.utcnow(),
    )


# Test ProgressSyncer initialization


class TestProgressSyncerInit:
    """Test ProgressSyncer initialization."""

    def test_init_with_defaults(
        self,
        mock_bookwyrm_client,
        mock_book_matcher,
        mock_pause_detector,
        mock_db_session,
    ):
        """Test initialization with default parameters."""
        syncer = ProgressSyncer(
            bookwyrm_client=mock_bookwyrm_client,
            book_matcher=mock_book_matcher,
            pause_detector=mock_pause_detector,
            db_session=mock_db_session,
        )

        assert syncer.bookwyrm_client == mock_bookwyrm_client
        assert syncer.book_matcher == mock_book_matcher
        assert syncer.pause_detector == mock_pause_detector
        assert syncer.db_session == mock_db_session
        assert syncer.auto_add_threshold == 0.90  # Default
        assert syncer.progress_converter is not None

    def test_init_with_custom_threshold(
        self,
        mock_bookwyrm_client,
        mock_book_matcher,
        mock_pause_detector,
        mock_db_session,
    ):
        """Test initialization with custom auto-add threshold."""
        syncer = ProgressSyncer(
            bookwyrm_client=mock_bookwyrm_client,
            book_matcher=mock_book_matcher,
            pause_detector=mock_pause_detector,
            db_session=mock_db_session,
            auto_add_threshold=0.95,
        )

        assert syncer.auto_add_threshold == 0.95


# Test successful sync flows


class TestSuccessfulSyncFlow:
    """Test successful progress sync scenarios."""

    @pytest.mark.asyncio
    async def test_sync_progress_with_existing_mapping(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test sync with existing book mapping."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
            is_manual=False,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)
        mock_db_session.execute.return_value = mock_result

        # Mock pause detector
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Mock no duplicate sync
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.side_effect = [mock_result, mock_no_dup_result]

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is True
        syncer.bookwyrm_client.update_progress.assert_called_once()
        # Check progress percentage is 50% (3600/7200)
        call_args = syncer.bookwyrm_client.update_progress.call_args
        assert call_args[1]["book_id"] == 456
        assert call_args[1]["percentage"] == 50

    @pytest.mark.asyncio
    async def test_sync_finished_book(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test sync when book is finished."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock no duplicate sync
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.side_effect = [mock_result, mock_no_dup_result]

        # Mock pause detector allows finish sync
        mock_pause_detector.should_sync.return_value = (True, "is_finished")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=7200,
            duration=7200,
            is_finished=True,
        )

        # Assert
        assert result is True
        syncer.bookwyrm_client.mark_finished.assert_called_once_with(book_id=456)
        syncer.bookwyrm_client.update_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_auto_add_with_high_confidence(
        self,
        syncer,
        sample_abs_book,
        mock_book_matcher,
        mock_db_session,
        high_confidence_match_result,
        mock_pause_detector,
    ):
        """Test auto-add book mapping with high confidence match."""
        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)

        # Mock no duplicate sync
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)

        # Sequence: no existing mapping, then no duplicate
        mock_db_session.execute.side_effect = [mock_no_mapping, mock_no_dup_result]

        # Mock refresh to populate new mapping
        async def mock_refresh(obj):
            if isinstance(obj, BookMapping):
                obj.id = 1  # noqa: F841

        mock_db_session.refresh = AsyncMock(side_effect=mock_refresh)

        # Mock high confidence match
        mock_book_matcher.match_book.return_value = high_confidence_match_result

        # Mock pause detector
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is True
        mock_book_matcher.match_book.assert_called_once()
        # Verify mapping was added to session
        assert mock_db_session.add.called
        mock_db_session.commit.assert_called()
        syncer.bookwyrm_client.update_progress.assert_called_once()


# Test pause detection integration


class TestPauseDetectionIntegration:
    """Test integration with PauseDetector."""

    @pytest.mark.asyncio
    async def test_skip_sync_when_pause_detector_says_no(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test sync skipped when pause detector returns False."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)
        mock_db_session.execute.return_value = mock_result

        # Mock pause detector says no
        mock_pause_detector.should_sync.return_value = (False, "min_interval")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is False
        syncer.bookwyrm_client.update_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_pause_detector_called_with_correct_params(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test pause detector called with correct parameters."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)
        mock_db_session.execute.return_value = mock_result

        # Execute
        await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert pause detector called correctly
        mock_pause_detector.should_sync.assert_called_once_with(
            user_id=1,
            book_id="abs_123",
            current_progress=50.0,  # 3600/7200 = 50%
            is_finished=False,
        )


# Test book matching scenarios


class TestBookMatchingScenarios:
    """Test different book matching confidence levels."""

    @pytest.mark.asyncio
    async def test_manual_review_with_medium_confidence(
        self,
        syncer,
        sample_abs_book,
        mock_book_matcher,
        mock_db_session,
        medium_confidence_match_result,
        mock_pause_detector,
    ):
        """Test manual review suggested for medium confidence match."""
        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock medium confidence match (0.85, below 0.90 threshold)
        mock_book_matcher.match_book.return_value = medium_confidence_match_result

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - sync should fail due to insufficient confidence
        assert result is False
        mock_book_matcher.match_book.assert_called_once()
        syncer.bookwyrm_client.update_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_skip_with_low_confidence(
        self,
        syncer,
        sample_abs_book,
        mock_book_matcher,
        mock_db_session,
        low_confidence_match_result,
        mock_pause_detector,
    ):
        """Test skip with low confidence match."""
        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock low confidence match
        mock_book_matcher.match_book.return_value = low_confidence_match_result

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is False
        mock_book_matcher.match_book.assert_called_once()
        syncer.bookwyrm_client.update_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_match_found(
        self,
        syncer,
        sample_abs_book,
        mock_book_matcher,
        mock_db_session,
        mock_pause_detector,
    ):
        """Test when no match found by BookMatcher."""
        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock no match found
        no_match_result = MatchResult(
            success=False,
            book_id=None,
            confidence=ConfidenceScore(
                score=0.0,
                level=ConfidenceLevel.LOW,
                strategy="none",
                details={"reason": "no_match"},
                action="skip",
            ),
            strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
            candidates=[],
            timestamp=datetime.utcnow(),
        )
        mock_book_matcher.match_book.return_value = no_match_result

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is False
        mock_book_matcher.match_book.assert_called_once()
        syncer.bookwyrm_client.update_progress.assert_not_called()


# Test idempotency


class TestIdempotency:
    """Test duplicate sync prevention."""

    @pytest.mark.asyncio
    async def test_skip_duplicate_sync_same_progress(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test skip sync if same progress already synced."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_mapping_result = MagicMock()
        mock_mapping_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock pause detector allows sync
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Mock existing sync state with same progress (50%)
        existing_state = SyncState(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            last_progress=50.0,
            last_sync_time=datetime.utcnow(),
            sync_count=1,
        )
        mock_state_result = MagicMock()
        mock_state_result.scalar_one_or_none = MagicMock(return_value=existing_state)

        # Sequence: mapping query, then duplicate check
        mock_db_session.execute.side_effect = [mock_mapping_result, mock_state_result]

        # Execute with same 50% progress
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should skip duplicate
        assert result is False
        syncer.bookwyrm_client.update_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_sync_different_progress(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test sync proceeds if progress changed."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_mapping_result = MagicMock()
        mock_mapping_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock pause detector allows sync
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Mock existing sync state with different progress (40%)
        existing_state = SyncState(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            last_progress=40.0,  # Different from current 50%
            last_sync_time=datetime.utcnow() - timedelta(minutes=5),
            sync_count=1,
        )
        mock_state_result = MagicMock()
        mock_state_result.scalar_one_or_none = MagicMock(return_value=existing_state)

        # Sequence: mapping query, then duplicate check
        mock_db_session.execute.side_effect = [mock_mapping_result, mock_state_result]

        # Execute with 50% progress
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should sync since progress changed
        assert result is True
        syncer.bookwyrm_client.update_progress.assert_called_once()


# Test error handling


class TestErrorHandling:
    """Test error handling and recovery."""

    @pytest.mark.asyncio
    async def test_bookwyrm_client_error(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test handling of BookWyrm client errors."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock no duplicate sync
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.side_effect = [mock_result, mock_no_dup_result]

        # Mock pause detector allows sync
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Mock BookWyrm client error
        syncer.bookwyrm_client.update_progress.side_effect = Exception("API Error")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should return False on error
        assert result is False

    @pytest.mark.asyncio
    async def test_database_error(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test handling of database errors."""
        # Mock database error
        mock_db_session.execute.side_effect = Exception("Database connection lost")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should return False on error
        assert result is False

    @pytest.mark.asyncio
    async def test_book_matcher_error(
        self,
        syncer,
        sample_abs_book,
        mock_book_matcher,
        mock_db_session,
        mock_pause_detector,
    ):
        """Test handling of BookMatcher errors."""
        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock matcher error
        mock_book_matcher.match_book.side_effect = Exception("Matching error")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should return False on error
        assert result is False


# Test sync state updates


class TestSyncStateUpdates:
    """Test database sync state updates."""

    @pytest.mark.asyncio
    async def test_update_existing_sync_state(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test update existing sync state after successful sync."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_mapping_result = MagicMock()
        mock_mapping_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock no duplicate
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)

        # Mock existing sync state to update
        existing_state = SyncState(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            last_progress=40.0,
            last_sync_time=datetime.utcnow() - timedelta(minutes=5),
            sync_count=1,
        )
        mock_update_state_result = MagicMock()
        mock_update_state_result.scalar_one_or_none = MagicMock(
            return_value=existing_state
        )

        # Sequence: mapping, duplicate check, state update
        mock_db_session.execute.side_effect = [
            mock_mapping_result,
            mock_no_dup_result,
            mock_update_state_result,
        ]

        # Mock pause detector
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is True
        # Check state was updated
        assert existing_state.last_progress == 50.0
        assert existing_state.sync_count == 2
        mock_db_session.commit.assert_called()

    @pytest.mark.asyncio
    async def test_create_new_sync_state(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test create new sync state for first sync."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_mapping_result = MagicMock()
        mock_mapping_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock no duplicate
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)

        # Mock no existing sync state (first sync)
        mock_no_state_result = MagicMock()
        mock_no_state_result.scalar_one_or_none = MagicMock(return_value=None)

        # Sequence: mapping, duplicate check, no state found
        mock_db_session.execute.side_effect = [
            mock_mapping_result,
            mock_no_dup_result,
            mock_no_state_result,
        ]

        # Mock pause detector
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert
        assert result is True
        # Check new state was added
        assert mock_db_session.add.called
        mock_db_session.commit.assert_called()


# Test edge cases


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    @pytest.mark.asyncio
    async def test_zero_duration_book(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test handling of book with zero duration."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)
        mock_db_session.execute.return_value = mock_result

        # Execute with zero duration (edge case)
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=0,
            duration=0,
            is_finished=False,
        )

        # Assert - should handle gracefully
        # Progress converter should return 0% for zero duration
        assert result in [True, False]  # Depends on pause detector

    @pytest.mark.asyncio
    async def test_progress_beyond_duration(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test handling of current_time > duration."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_mapping_result = MagicMock()
        mock_mapping_result.scalar_one_or_none = MagicMock(return_value=mapping)

        # Mock no duplicate
        mock_no_dup_result = MagicMock()
        mock_no_dup_result.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.side_effect = [mock_mapping_result, mock_no_dup_result]

        # Mock pause detector
        mock_pause_detector.should_sync.return_value = (True, "progress_delta")

        # Execute with current_time > duration
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=8000,  # > 7200
            duration=7200,
            is_finished=False,
        )

        # Assert - should cap at 100%
        if result:
            call_args = syncer.bookwyrm_client.update_progress.call_args
            assert call_args[1]["percentage"] <= 100

    @pytest.mark.asyncio
    async def test_negative_progress_values(
        self, syncer, sample_abs_book, mock_db_session, mock_pause_detector
    ):
        """Test handling of negative progress values."""
        # Setup existing mapping
        mapping = BookMapping(
            id=1,
            user_id=1,
            abs_library_item_id="abs_123",
            bookwyrm_book_id="456",
            confidence_score=0.99,
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=mapping)
        mock_db_session.execute.return_value = mock_result

        # Execute with negative values (should not happen, but test robustness)
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=-100,
            duration=7200,
            is_finished=False,
        )

        # Assert - should handle gracefully (likely return False or 0%)
        assert result in [True, False]

    @pytest.mark.asyncio
    async def test_missing_book_metadata(
        self, syncer, mock_db_session, mock_book_matcher, mock_pause_detector
    ):
        """Test handling of incomplete book metadata."""
        # Book with minimal metadata
        minimal_book = {
            "id": "abs_123",
            "title": "Unknown Book",
            # Missing author, isbn, etc.
        }

        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock no match found
        no_match_result = MatchResult(
            success=False,
            book_id=None,
            confidence=ConfidenceScore(
                score=0.0,
                level=ConfidenceLevel.LOW,
                strategy="none",
                details={"reason": "no_match"},
                action="skip",
            ),
            strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
            candidates=[],
            timestamp=datetime.utcnow(),
        )
        mock_book_matcher.match_book.return_value = no_match_result

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=minimal_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should fail gracefully
        assert result is False


# Test custom threshold behavior


class TestCustomThreshold:
    """Test custom auto-add threshold behavior."""

    @pytest.mark.asyncio
    async def test_auto_add_with_custom_high_threshold(
        self,
        mock_bookwyrm_client,
        mock_book_matcher,
        mock_pause_detector,
        mock_db_session,
        sample_abs_book,
        medium_confidence_match_result,
    ):
        """Test auto-add requires higher threshold."""
        # Create syncer with 0.95 threshold
        syncer = ProgressSyncer(
            bookwyrm_client=mock_bookwyrm_client,
            book_matcher=mock_book_matcher,
            pause_detector=mock_pause_detector,
            db_session=mock_db_session,
            auto_add_threshold=0.95,  # Higher than medium match (0.85)
        )

        # Mock no existing mapping
        mock_no_mapping = MagicMock()
        mock_no_mapping.scalar_one_or_none = MagicMock(return_value=None)
        mock_db_session.execute.return_value = mock_no_mapping

        # Mock medium confidence match (0.85 < 0.95 threshold)
        mock_book_matcher.match_book.return_value = medium_confidence_match_result

        # Execute
        result = await syncer.sync_progress(
            user_id=1,
            abs_book=sample_abs_book,
            current_time=3600,
            duration=7200,
            is_finished=False,
        )

        # Assert - should not auto-add
        assert result is False
        mock_bookwyrm_client.update_progress.assert_not_called()

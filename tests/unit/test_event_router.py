"""
Unit tests for EventRouter.

Tests event validation, routing logic, and error handling.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from src.bookwyrm.client import BookWyrmClient
from src.database.models import User
from src.matching import BookMatcher
from src.sync.pause_detector import PauseDetector
from src.worker.event_router import EventRouter, ProgressEvent


@pytest.fixture
def mock_bookwyrm_client():
    """Create mock BookWyrm client."""
    client = MagicMock(spec=BookWyrmClient)
    client.update_progress = AsyncMock(return_value=None)
    client.mark_finished = AsyncMock(return_value=None)
    return client


@pytest.fixture
def mock_book_matcher():
    """Create mock book matcher."""
    matcher = MagicMock(spec=BookMatcher)
    return matcher


@pytest.fixture
def mock_pause_detector():
    """Create mock pause detector."""
    detector = MagicMock(spec=PauseDetector)
    detector.should_sync = MagicMock(return_value=(True, "Test trigger"))
    return detector


@pytest.fixture
def event_router(mock_bookwyrm_client, mock_book_matcher, mock_pause_detector):
    """Create EventRouter instance with mocked dependencies."""
    return EventRouter(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        pause_detector=mock_pause_detector,
    )


@pytest.fixture
def mock_user():
    """Create mock user."""
    user = MagicMock(spec=User)
    user.id = 1
    user.username = "testuser"
    user.auto_add_books = True
    user.pause_detection_minutes = 2
    user.min_progress_change = 5
    return user


@pytest.fixture
def mock_db_session():
    """Create mock database session."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    return session


@pytest.fixture
def valid_event():
    """Valid progress event."""
    return {
        "libraryItemId": "abc123",
        "progress": 0.5,
        "currentTime": 1800.0,
        "duration": 3600.0,
        "isFinished": False,
    }


class TestProgressEvent:
    """Test ProgressEvent validation schema."""

    def test_valid_event(self, valid_event):
        """Test validation of valid event."""
        event = ProgressEvent(**valid_event)
        assert event.library_item_id == "abc123"
        assert event.progress == 0.5
        assert event.current_time == 1800.0
        assert event.duration == 3600.0
        assert event.is_finished is False

    def test_invalid_progress_too_high(self):
        """Test validation fails for progress > 1.0."""
        with pytest.raises(ValidationError) as exc_info:
            ProgressEvent(
                libraryItemId="abc123",
                progress=1.5,
                currentTime=1800.0,
                duration=3600.0,
                isFinished=False,
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("progress",) for e in errors)

    def test_invalid_progress_negative(self):
        """Test validation fails for negative progress."""
        with pytest.raises(ValidationError) as exc_info:
            ProgressEvent(
                libraryItemId="abc123",
                progress=-0.1,
                currentTime=1800.0,
                duration=3600.0,
                isFinished=False,
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("progress",) for e in errors)

    def test_invalid_current_time_negative(self):
        """Test validation fails for negative current_time."""
        with pytest.raises(ValidationError) as exc_info:
            ProgressEvent(
                libraryItemId="abc123",
                progress=0.5,
                currentTime=-10.0,
                duration=3600.0,
                isFinished=False,
            )
        errors = exc_info.value.errors()
        # Field alias 'currentTime' means the error location is different
        assert any(
            "current_time" in str(e["loc"]) or "currentTime" in str(e["loc"])
            for e in errors
        )

    def test_invalid_duration_zero(self):
        """Test validation fails for zero duration."""
        with pytest.raises(ValidationError) as exc_info:
            ProgressEvent(
                libraryItemId="abc123",
                progress=0.5,
                currentTime=1800.0,
                duration=0.0,
                isFinished=False,
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("duration",) for e in errors)

    def test_missing_required_field(self):
        """Test validation fails for missing required field."""
        with pytest.raises(ValidationError) as exc_info:
            ProgressEvent(
                libraryItemId="abc123",
                progress=0.5,
                currentTime=1800.0,
                # duration missing
                isFinished=False,
            )
        errors = exc_info.value.errors()
        assert any(e["loc"] == ("duration",) for e in errors)


class TestEventRouter:
    """Test EventRouter class."""

    @pytest.mark.asyncio
    async def test_valid_event_routed_to_syncer(
        self,
        event_router,
        mock_user,
        valid_event,
        mock_db_session,
    ):
        """Test valid event is routed to ProgressSyncer."""
        # Mock ProgressSyncer.sync_progress to return True
        with patch("src.worker.event_router.ProgressSyncer") as mock_syncer_class:
            mock_syncer = MagicMock()
            mock_syncer.sync_progress = AsyncMock(return_value=True)
            mock_syncer_class.return_value = mock_syncer

            success = await event_router.validate_and_route(
                user_id=1,
                user=mock_user,
                raw_event=valid_event,
                db_session=mock_db_session,
            )

            assert success is True
            mock_syncer.sync_progress.assert_called_once()

    @pytest.mark.asyncio
    async def test_invalid_event_rejected(
        self,
        event_router,
        mock_user,
        mock_db_session,
    ):
        """Test invalid event is rejected."""
        invalid_event = {
            "libraryItemId": "abc123",
            "progress": 2.0,  # Invalid: > 1.0
            "currentTime": 1800.0,
            "duration": 3600.0,
            "isFinished": False,
        }

        success = await event_router.validate_and_route(
            user_id=1,
            user=mock_user,
            raw_event=invalid_event,
            db_session=mock_db_session,
        )

        assert success is False

    @pytest.mark.asyncio
    async def test_missing_fields_handled(
        self,
        event_router,
        mock_user,
        mock_db_session,
    ):
        """Test event with missing required fields is handled gracefully."""
        incomplete_event = {
            "libraryItemId": "abc123",
            "progress": 0.5,
            # Missing currentTime, duration, isFinished
        }

        success = await event_router.validate_and_route(
            user_id=1,
            user=mock_user,
            raw_event=incomplete_event,
            db_session=mock_db_session,
        )

        assert success is False

    @pytest.mark.asyncio
    async def test_sync_failure_handled(
        self,
        event_router,
        mock_user,
        valid_event,
        mock_db_session,
    ):
        """Test sync failure is handled gracefully."""
        # Mock ProgressSyncer to return False
        with patch("src.worker.event_router.ProgressSyncer") as mock_syncer_class:
            mock_syncer = MagicMock()
            mock_syncer.sync_progress = AsyncMock(return_value=False)
            mock_syncer_class.return_value = mock_syncer

            success = await event_router.validate_and_route(
                user_id=1,
                user=mock_user,
                raw_event=valid_event,
                db_session=mock_db_session,
            )

            assert success is False

    @pytest.mark.asyncio
    async def test_exception_in_sync_handled(
        self,
        event_router,
        mock_user,
        valid_event,
        mock_db_session,
    ):
        """Test exception during sync is handled gracefully."""
        # Mock ProgressSyncer to raise exception
        with patch("src.worker.event_router.ProgressSyncer") as mock_syncer_class:
            mock_syncer = MagicMock()
            mock_syncer.sync_progress = AsyncMock(side_effect=Exception("Test error"))
            mock_syncer_class.return_value = mock_syncer

            success = await event_router.validate_and_route(
                user_id=1,
                user=mock_user,
                raw_event=valid_event,
                db_session=mock_db_session,
            )

            assert success is False

    @pytest.mark.asyncio
    async def test_enrich_event_with_metadata(
        self,
        event_router,
        valid_event,
    ):
        """Test enriching event with metadata from Audiobookshelf."""
        # Mock Audiobookshelf client
        mock_abs_client = AsyncMock()
        mock_metadata = MagicMock()
        mock_metadata.title = "Test Book"
        mock_metadata.author = "Test Author"
        mock_metadata.isbn = "1234567890"
        mock_metadata.asin = "B00TEST"
        mock_abs_client.get_library_metadata = AsyncMock(return_value=mock_metadata)

        enriched = await event_router.enrich_event_with_metadata(
            event=valid_event.copy(),
            library_item_id="abc123",
            abs_client=mock_abs_client,
        )

        assert enriched["title"] == "Test Book"
        assert enriched["author"] == "Test Author"
        assert enriched["isbn"] == "1234567890"
        assert enriched["asin"] == "B00TEST"

    @pytest.mark.asyncio
    async def test_enrich_event_metadata_failure(
        self,
        event_router,
        valid_event,
    ):
        """Test enrichment handles metadata fetch failure gracefully."""
        # Mock Audiobookshelf client to raise exception
        mock_abs_client = AsyncMock()
        mock_abs_client.get_library_metadata = AsyncMock(
            side_effect=Exception("API error")
        )

        enriched = await event_router.enrich_event_with_metadata(
            event=valid_event.copy(),
            library_item_id="abc123",
            abs_client=mock_abs_client,
        )

        # Should fall back to "Unknown"
        assert enriched["title"] == "Unknown"
        assert enriched["author"] == "Unknown"

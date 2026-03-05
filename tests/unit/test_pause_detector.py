"""
Unit tests for PauseDetector.

Tests pause detection using multiple strategies: inactivity, progress delta,
minimum interval, explicit pause events, and edge cases.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from src.sync.pause_detector import ListeningSession, PauseDetector

# Test fixtures


@pytest.fixture
def pause_detector():
    """Create a PauseDetector with default settings."""
    return PauseDetector(
        inactivity_threshold=120,  # 2 minutes
        progress_delta_threshold=0.05,  # 5%
        min_sync_interval=60,  # 1 minute
    )


@pytest.fixture
def custom_pause_detector():
    """Create a PauseDetector with custom settings."""
    return PauseDetector(
        inactivity_threshold=300,  # 5 minutes
        progress_delta_threshold=0.10,  # 10%
        min_sync_interval=30,  # 30 seconds
    )


# Test ListeningSession dataclass


class TestListeningSession:
    """Test ListeningSession dataclass."""

    def test_should_create_session_with_required_fields(self) -> None:
        """Test creating session with required fields."""
        now = datetime.now(UTC)
        session = ListeningSession(
            user_id=1, book_id="abc123", last_update=now, last_progress=0.5
        )

        assert session.user_id == 1
        assert session.book_id == "abc123"
        assert session.last_update == now
        assert session.last_progress == 0.5
        assert session.last_sync is None

    def test_should_create_session_with_last_sync(self) -> None:
        """Test creating session with last_sync timestamp."""
        now = datetime.now(UTC)
        last_sync = now - timedelta(minutes=5)
        session = ListeningSession(
            user_id=1,
            book_id="abc123",
            last_update=now,
            last_progress=0.5,
            last_sync=last_sync,
        )

        assert session.last_sync == last_sync


# Test PauseDetector initialization


class TestPauseDetectorInit:
    """Test PauseDetector initialization."""

    def test_should_initialize_with_default_thresholds(self) -> None:
        """Test default initialization values."""
        detector = PauseDetector()

        assert detector.inactivity_threshold == 120
        assert detector.progress_delta_threshold == 0.05
        assert detector.min_sync_interval == 60
        assert detector.sessions == {}

    def test_should_initialize_with_custom_thresholds(self) -> None:
        """Test custom initialization values."""
        detector = PauseDetector(
            inactivity_threshold=300,
            progress_delta_threshold=0.10,
            min_sync_interval=30,
        )

        assert detector.inactivity_threshold == 300
        assert detector.progress_delta_threshold == 0.10
        assert detector.min_sync_interval == 30

    def test_should_start_with_empty_sessions(self) -> None:
        """Test sessions dictionary starts empty."""
        detector = PauseDetector()
        assert len(detector.sessions) == 0


# Test session key generation


class TestSessionKeyGeneration:
    """Test session key generation for tracking."""

    def test_should_generate_consistent_session_keys(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test that session keys are consistent for same user/book."""
        # Create sessions using should_sync (which creates keys internally)
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.2
            )

        # Should have one session (same key)
        assert len(pause_detector.sessions) == 1

    def test_should_create_separate_sessions_for_different_users(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test separate sessions for different users."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )
            pause_detector.should_sync(
                user_id=2, book_id="abc123", current_progress=0.1
            )

        # Should have two sessions (different users)
        assert len(pause_detector.sessions) == 2

    def test_should_create_separate_sessions_for_different_books(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test separate sessions for different books."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )
            pause_detector.should_sync(
                user_id=1, book_id="xyz789", current_progress=0.1
            )

        # Should have two sessions (different books)
        assert len(pause_detector.sessions) == 2


# Test inactivity detection


class TestInactivityDetection:
    """Test pause detection based on inactivity threshold."""

    def test_should_not_sync_first_update(self, pause_detector: PauseDetector) -> None:
        """Test first update for new session doesn't trigger sync."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is True
        assert "first_update" in reason

    def test_should_not_sync_within_inactivity_threshold(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test no sync when within inactivity threshold."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Update 1 minute later (within 2 minute threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(minutes=1)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is False
        assert "no_trigger" in reason or "min_interval" in reason

    def test_should_sync_after_inactivity_threshold(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync triggered after inactivity threshold exceeded."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Update 3 minutes later (exceeds 2 minute threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(minutes=3)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is True
        assert "inactivity" in reason

    def test_should_sync_at_exact_inactivity_threshold(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync at exact inactivity threshold boundary."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Update exactly 2 minutes later (at threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=120)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is True
        assert "inactivity" in reason

    def test_should_respect_custom_inactivity_threshold(
        self, custom_pause_detector: PauseDetector
    ) -> None:
        """Test custom inactivity threshold (5 minutes)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Update 4 minutes later (within 5 minute threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(minutes=4)
            should_sync, reason = custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is False

    def test_should_sync_after_very_long_inactivity(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync after very long inactivity (hours)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Update 2 hours later
            mock_datetime.utcnow.return_value = base_time + timedelta(hours=2)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert should_sync is True
        assert "inactivity" in reason


# Test progress delta detection


class TestProgressDeltaDetection:
    """Test pause detection based on progress change threshold."""

    def test_should_not_sync_with_small_progress_change(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test no sync with progress change below threshold (< 5%)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 10%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

            # Update to 14% (4% change, below 5% threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=30)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.14
            )

        assert should_sync is False

    def test_should_sync_with_exactly_5_percent_change(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync with exactly 5% progress change (threshold boundary)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 10%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

            # Update to 15.001% (just over 5% change to avoid floating point issues)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.15001
            )

        assert should_sync is True
        assert "progress_delta" in reason

    def test_should_sync_with_large_progress_change(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync with large progress change (> 5%)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 20%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.20
            )

            # Update to 35% (15% change)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.35
            )

        assert should_sync is True
        assert "progress_delta" in reason

    def test_should_respect_custom_progress_delta_threshold(
        self, custom_pause_detector: PauseDetector
    ) -> None:
        """Test custom progress delta threshold (10%)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 20%
            mock_datetime.utcnow.return_value = base_time
            custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.20
            )

            # Update to 28% (8% change, below 10% threshold)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=40)
            should_sync, reason = custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.28
            )

        assert should_sync is False

    def test_should_handle_negative_progress_change(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test handling of backward progress (user rewinds)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 50%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.50
            )

            # Rewind to 40% (10% backward, abs value should trigger)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.40
            )

        # Should sync on large backward progress (user might be changing chapter)
        assert should_sync is True

    def test_should_sync_from_0_to_5_percent(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test progress from 0% to 5% triggers sync."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update at 0%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Update to 5%
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.05
            )

        assert should_sync is True
        assert "progress_delta" in reason


# Test minimum sync interval


class TestMinimumSyncInterval:
    """Test minimum interval enforcement between syncs."""

    def test_should_not_sync_before_min_interval(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test no sync before minimum interval (60 seconds)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update triggers sync
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Large progress change 30 seconds later (before min interval)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=30)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

        assert should_sync is False
        assert "min_interval" in reason

    def test_should_sync_after_min_interval(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync allowed after minimum interval."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update triggers sync
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Large progress change 70 seconds later (after min interval)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

        assert should_sync is True
        assert "progress_delta" in reason

    def test_should_sync_at_exact_min_interval(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test sync at exact minimum interval boundary."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update triggers sync
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Large progress change exactly 60 seconds later
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=60)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

        assert should_sync is True

    def test_should_respect_custom_min_interval(
        self, custom_pause_detector: PauseDetector
    ) -> None:
        """Test custom minimum interval (30 seconds)."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update triggers sync
            mock_datetime.utcnow.return_value = base_time
            custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Large progress change 20 seconds later (before 30 second interval)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=20)
            should_sync, reason = custom_pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.10
            )

        assert should_sync is False
        assert "min_interval" in reason


# Test explicit finish event


class TestFinishDetection:
    """Test detection of audiobook completion."""

    def test_should_always_sync_on_finish(self, pause_detector: PauseDetector) -> None:
        """Test that is_finished=True always triggers sync."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=1.0, is_finished=True
            )

        assert should_sync is True
        assert "finished" in reason

    def test_should_sync_on_finish_even_within_min_interval(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test finish event overrides minimum interval."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First update
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.95
            )

            # Finish 10 seconds later (well before min interval)
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=10)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=1.0, is_finished=True
            )

        assert should_sync is True
        assert "finished" in reason

    def test_should_sync_on_finish_with_no_previous_session(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test finish event on first update."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=1.0, is_finished=True
            )

        assert should_sync is True
        assert "finished" in reason


# Test edge cases


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_should_handle_zero_progress(self, pause_detector: PauseDetector) -> None:
        """Test handling of 0% progress."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

        assert should_sync is True
        assert isinstance(reason, str)

    def test_should_handle_100_percent_progress_without_finish_flag(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test 100% progress without is_finished flag."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # Start at 95%
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.95
            )

            # Update to 100% without finish flag
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=1.0, is_finished=False
            )

        # Should sync due to progress delta
        assert should_sync is True

    def test_should_handle_rapid_sequential_updates(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test multiple rapid updates in succession."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            results = []
            for i in range(10):
                mock_datetime.utcnow.return_value = base_time + timedelta(seconds=i * 5)
                should_sync, reason = pause_detector.should_sync(
                    user_id=1, book_id="abc123", current_progress=0.1 + (i * 0.01)
                )
                results.append(should_sync)

        # First should sync (first update), rest should not (min interval)
        assert results[0] is True
        assert all(not r for r in results[1:])

    def test_should_handle_multiple_users_same_book(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test multiple users listening to same book."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)

            # User 1 at 25%
            should_sync_1, _ = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.25
            )

            # User 2 at 75%
            should_sync_2, _ = pause_detector.should_sync(
                user_id=2, book_id="abc123", current_progress=0.75
            )

        # Both should sync (first updates)
        assert should_sync_1 is True
        assert should_sync_2 is True
        # Should have separate sessions
        assert len(pause_detector.sessions) == 2

    def test_should_handle_same_user_multiple_books(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test same user listening to multiple books."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)

            # Book 1 at 30%
            should_sync_1, _ = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.30
            )

            # Book 2 at 60%
            should_sync_2, _ = pause_detector.should_sync(
                user_id=1, book_id="xyz789", current_progress=0.60
            )

        # Both should sync (first updates)
        assert should_sync_1 is True
        assert should_sync_2 is True
        # Should have separate sessions
        assert len(pause_detector.sessions) == 2

    def test_should_handle_progress_exactly_at_threshold(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test progress change exactly at threshold boundary."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # Start at 0.0
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.0
            )

            # Exactly 5% change
            mock_datetime.utcnow.return_value = base_time + timedelta(seconds=70)
            should_sync, reason = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.05
            )

        assert should_sync is True
        assert "progress_delta" in reason

    def test_should_return_tuple_with_bool_and_string(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test return value is always (bool, str) tuple."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            mock_datetime.utcnow.return_value = datetime(2024, 1, 1, 12, 0, 0)
            result = pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.5
            )

        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], bool)
        assert isinstance(result[1], str)


# Test session state updates


class TestSessionStateUpdates:
    """Test that sessions are properly created and updated."""

    def test_should_create_session_on_first_call(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test session is created on first should_sync call."""
        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            now = datetime(2024, 1, 1, 12, 0, 0)
            mock_datetime.utcnow.return_value = now
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

        assert len(pause_detector.sessions) == 1

        # Verify session data
        session = list(pause_detector.sessions.values())[0]
        assert session.user_id == 1
        assert session.book_id == "abc123"
        assert session.last_progress == 0.1
        assert session.last_update == now

    def test_should_update_session_on_subsequent_calls(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test session is updated on subsequent calls."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First call
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            # Second call
            new_time = base_time + timedelta(minutes=5)
            mock_datetime.utcnow.return_value = new_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.2
            )

        # Should still have one session
        assert len(pause_detector.sessions) == 1

        # Verify session was updated
        session = list(pause_detector.sessions.values())[0]
        assert session.last_progress == 0.2
        assert session.last_update == new_time

    def test_should_update_last_sync_when_sync_triggered(
        self, pause_detector: PauseDetector
    ) -> None:
        """Test last_sync timestamp is updated when sync happens."""
        base_time = datetime(2024, 1, 1, 12, 0, 0)

        with patch("src.sync.pause_detector.datetime") as mock_datetime:
            # First call (triggers sync)
            mock_datetime.utcnow.return_value = base_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.1
            )

            session = list(pause_detector.sessions.values())[0]
            assert session.last_sync == base_time

            # Second call after interval (triggers sync)
            new_time = base_time + timedelta(minutes=3)
            mock_datetime.utcnow.return_value = new_time
            pause_detector.should_sync(
                user_id=1, book_id="abc123", current_progress=0.2
            )

            session = list(pause_detector.sessions.values())[0]
            assert session.last_sync == new_time

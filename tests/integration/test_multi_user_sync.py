"""
Integration tests for multi-user sync functionality.

Tests that multiple users can sync independently with isolated data.
"""

import sqlite3
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import exc
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, SyncState, User
from src.sync.pause_detector import PauseDetector
from src.sync.progress_syncer import ProgressSyncer
from src.user_config_pkg.user_config import UserConfigManager


@pytest.fixture
async def db_session():
    """Create in-memory database for testing."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except (sqlite3.OperationalError, exc.OperationalError) as e:
        if "already exists" not in str(e).lower():
            raise

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def user1(db_session, valid_env):
    """Create first test user with auto_add enabled."""
    user = User(
        username="alice_abs",
        abs_password=encrypt_password("password123"),
        bookwyrm_username="alice_bw",
        bookwyrm_password=encrypt_password("password456"),
        auto_add_books=True,
        pause_detection_minutes=2,
        min_progress_change=5,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def user2(db_session, valid_env):
    """Create second test user with auto_add disabled."""
    user = User(
        username="bob_abs",
        abs_password=encrypt_password("password789"),
        bookwyrm_username="bob_bw",
        bookwyrm_password=encrypt_password("password012"),
        auto_add_books=False,  # Different setting
        pause_detection_minutes=5,  # Different threshold
        min_progress_change=10,  # Different threshold
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def config_manager():
    """Create user config manager."""
    return UserConfigManager()


@pytest.fixture
def mock_bookwyrm_client():
    """Create mock BookWyrm client."""
    client = AsyncMock()
    client.search_books.return_value = []
    client.add_to_shelf = AsyncMock(return_value=True)
    client.update_progress = AsyncMock(return_value=True)
    client.start_book = AsyncMock(return_value=True)
    client.finish_book = AsyncMock(return_value=True)
    return client


@pytest.fixture
def mock_book_matcher():
    """Create mock book matcher."""
    matcher = MagicMock()
    matcher.find_or_match_book.return_value = None
    return matcher


class TestMultiUserDataIsolation:
    """Test that user data is properly isolated."""

    @pytest.mark.asyncio
    async def test_users_have_different_config(
        self, db_session, user1, user2, config_manager
    ):
        """Test that different users have different configurations."""
        config1 = await config_manager.get_config(user1.id, db_session)
        config2 = await config_manager.get_config(user2.id, db_session)

        # Verify different settings
        assert config1.auto_add_books is True
        assert config2.auto_add_books is False

        assert config1.pause_detection_minutes == 2
        assert config2.pause_detection_minutes == 5

        assert config1.min_progress_change == 5
        assert config2.min_progress_change == 10

    @pytest.mark.asyncio
    async def test_users_have_separate_book_mappings(self, db_session, user1, user2):
        """Test that book mappings are isolated per user."""
        # Create mappings for both users
        mapping1 = BookMapping(
            user_id=user1.id,
            abs_library_item_id="abs_book_1",
            bookwyrm_book_id="100",
            confidence_score=0.95,
        )
        mapping2 = BookMapping(
            user_id=user2.id,
            abs_library_item_id="abs_book_1",  # Same ABS book
            bookwyrm_book_id="200",  # Different BW book
            confidence_score=0.90,
        )
        db_session.add(mapping1)
        db_session.add(mapping2)
        await db_session.commit()

        # Verify both mappings exist independently
        from sqlalchemy import select

        result = await db_session.execute(
            select(BookMapping).where(BookMapping.user_id == user1.id)
        )
        user1_mappings = result.scalars().all()
        assert len(user1_mappings) == 1
        assert user1_mappings[0].bookwyrm_book_id == "100"

        result = await db_session.execute(
            select(BookMapping).where(BookMapping.user_id == user2.id)
        )
        user2_mappings = result.scalars().all()
        assert len(user2_mappings) == 1
        assert user2_mappings[0].bookwyrm_book_id == "200"

    @pytest.mark.asyncio
    async def test_users_have_separate_sync_state(self, db_session, user1, user2):
        """Test that sync states are isolated per user."""
        # Create book mappings first
        mapping1 = BookMapping(
            user_id=user1.id,
            abs_library_item_id="abs_book_1",
            bookwyrm_book_id="100",
            confidence_score=0.95,
        )
        mapping2 = BookMapping(
            user_id=user2.id,
            abs_library_item_id="abs_book_1",
            bookwyrm_book_id="200",
            confidence_score=0.95,
        )
        db_session.add(mapping1)
        db_session.add(mapping2)
        await db_session.commit()
        await db_session.refresh(mapping1)
        await db_session.refresh(mapping2)

        # Create sync states
        state1 = SyncState(
            user_id=user1.id,
            abs_library_item_id="abs_book_1",
            last_progress=0.25,
            last_sync_time=datetime.now(UTC),
            sync_count=1,
        )
        state2 = SyncState(
            user_id=user2.id,
            abs_library_item_id="abs_book_1",
            last_progress=0.75,
            last_sync_time=datetime.now(UTC),
            sync_count=5,
        )
        db_session.add(state1)
        db_session.add(state2)
        await db_session.commit()

        # Verify sync states are isolated
        from sqlalchemy import select

        result = await db_session.execute(
            select(SyncState).where(SyncState.user_id == user1.id)
        )
        user1_states = result.scalars().all()
        assert len(user1_states) == 1
        assert user1_states[0].last_progress == 0.25
        assert user1_states[0].sync_count == 1

        result = await db_session.execute(
            select(SyncState).where(SyncState.user_id == user2.id)
        )
        user2_states = result.scalars().all()
        assert len(user2_states) == 1
        assert user2_states[0].last_progress == 0.75
        assert user2_states[0].sync_count == 5


class TestMultiUserConfigManager:
    """Test config manager with multiple users."""

    @pytest.mark.asyncio
    async def test_cache_isolates_users(self, db_session, user1, user2, config_manager):
        """Test that cache properly isolates user configs."""
        # Load both configs
        config1 = await config_manager.get_config(user1.id, db_session)
        config2 = await config_manager.get_config(user2.id, db_session)

        # Both should be cached
        assert config_manager.should_auto_add_books(user1.id) is True
        assert config_manager.should_auto_add_books(user2.id) is False

        # Invalidate user1
        config_manager.invalidate_cache(user1.id)

        # User2 should still be cached
        assert config_manager.should_auto_add_books(user2.id) is False

        # User1 should raise error (not cached)
        with pytest.raises(ValueError, match="not cached"):
            config_manager.should_auto_add_books(user1.id)

    @pytest.mark.asyncio
    async def test_update_config_for_one_user(
        self, db_session, user1, user2, config_manager
    ):
        """Test that updating one user's config doesn't affect others."""
        # Load both configs
        await config_manager.get_config(user1.id, db_session)
        await config_manager.get_config(user2.id, db_session)

        # Update user1
        updated_config = await config_manager.update_config(
            user1.id, db_session, pause_detection_minutes=10
        )

        # Verify user1 updated
        assert updated_config.pause_detection_minutes == 10

        # Verify user2 unchanged
        config2 = await config_manager.get_config(user2.id, db_session)
        assert config2.pause_detection_minutes == 5  # Original value


class TestMultiUserPauseDetection:
    """Test pause detection with different thresholds per user."""

    @pytest.mark.asyncio
    async def test_different_pause_thresholds(
        self, db_session, user1, user2, config_manager
    ):
        """Test that users have different pause detection thresholds."""
        # Load configs
        await config_manager.get_config(user1.id, db_session)
        await config_manager.get_config(user2.id, db_session)

        # Create detectors with different thresholds for each user
        detector1 = PauseDetector(
            inactivity_threshold=config_manager.get_pause_threshold(user1.id) * 60,
            progress_delta_threshold=config_manager.get_min_progress_change(user1.id)
            / 100,
        )
        detector2 = PauseDetector(
            inactivity_threshold=config_manager.get_pause_threshold(user2.id) * 60,
            progress_delta_threshold=config_manager.get_min_progress_change(user2.id)
            / 100,
        )

        # First sync for both users (should always sync on first update)
        should_sync, reason = detector1.should_sync(
            user_id=user1.id,
            book_id="book1",
            current_progress=0.5,
            is_finished=False,
        )
        assert should_sync
        assert reason == "first_update"

        should_sync, reason = detector2.should_sync(
            user_id=user2.id,
            book_id="book1",
            current_progress=0.5,
            is_finished=False,
        )
        assert should_sync
        assert reason == "first_update"

        # Simulate time passing - manually update session timestamps
        # Need to update both last_update and last_sync to simulate time passage
        time.sleep(0.1)  # Small delay to ensure different timestamp

        # User1: Should sync after 3 min (exceeds 2 min threshold)
        # Update both last_update (for inactivity check) and last_sync (to bypass min_interval)
        session_key1 = f"{user1.id}:book1"
        old_time = datetime.now(UTC) - timedelta(minutes=3)
        detector1.sessions[session_key1].last_update = old_time
        detector1.sessions[session_key1].last_sync = old_time
        should_sync, reason = detector1.should_sync(
            user_id=user1.id,
            book_id="book1",
            current_progress=0.51,  # 1% change (below 5% threshold)
            is_finished=False,
        )
        assert should_sync
        assert reason == "inactivity"

        # User2: Should NOT sync after 3 min (below 5 min threshold)
        session_key2 = f"{user2.id}:book1"
        old_time2 = datetime.now(UTC) - timedelta(minutes=3)
        detector2.sessions[session_key2].last_update = old_time2
        detector2.sessions[session_key2].last_sync = old_time2
        should_sync, reason = detector2.should_sync(
            user_id=user2.id,
            book_id="book1",
            current_progress=0.51,  # 1% change (below 10% threshold)
            is_finished=False,
        )
        assert not should_sync
        assert reason == "no_trigger"


class TestMultiUserEndToEnd:
    """End-to-end tests with multiple users syncing."""

    @pytest.mark.asyncio
    async def test_two_users_sync_same_book_different_progress(
        self,
        db_session,
        user1,
        user2,
        config_manager,
        mock_bookwyrm_client,
        mock_book_matcher,
    ):
        """Test two users syncing the same book with different progress."""
        # Create mappings for both users
        mapping1 = BookMapping(
            user_id=user1.id,
            abs_library_item_id="book1",
            bookwyrm_book_id="100",
            confidence_score=0.95,
        )
        mapping2 = BookMapping(
            user_id=user2.id,
            abs_library_item_id="book1",  # Same ABS book
            bookwyrm_book_id="100",  # Same BW book
            confidence_score=0.95,
        )
        db_session.add(mapping1)
        db_session.add(mapping2)
        await db_session.commit()
        await db_session.refresh(mapping1)
        await db_session.refresh(mapping2)

        # Mock book matcher to return existing mappings
        async def mock_find_or_match(user_id, abs_book_id, session, **kwargs):
            if user_id == user1.id:
                return mapping1
            if user_id == user2.id:
                return mapping2
            return None

        mock_book_matcher.find_or_match_book = AsyncMock(side_effect=mock_find_or_match)

        # Create mock audiobookshelf client
        mock_abs_client = MagicMock()
        mock_abs_client.get_library_item = AsyncMock(return_value=None)

        # Create progress syncer with required dependencies
        pause_detector = PauseDetector()
        syncer1 = ProgressSyncer(
            bookwyrm_client=mock_bookwyrm_client,
            book_matcher=mock_book_matcher,
            audiobookshelf_client=mock_abs_client,
            pause_detector=pause_detector,
            db_session=db_session,
        )

        # Sync user1 to 25%
        abs_book1 = {
            "id": "book1",
            "title": "The Great Book",
            "author": "John Doe",
        }
        result1 = await syncer1.sync_progress(
            user_id=user1.id,
            abs_book=abs_book1,
            current_time=150.0,
            duration=600.0,
            is_finished=False,
        )
        assert result1 is True

        # Sync user2 to 75%
        abs_book2 = {
            "id": "book1",
            "title": "The Great Book",
            "author": "John Doe",
        }
        result2 = await syncer1.sync_progress(
            user_id=user2.id,
            abs_book=abs_book2,
            current_time=450.0,
            duration=600.0,
            is_finished=False,
        )
        assert result2 is True

        # Verify separate sync states
        from sqlalchemy import select

        result = await db_session.execute(
            select(SyncState)
            .where(SyncState.user_id == user1.id)
            .where(SyncState.abs_library_item_id == "book1")
        )
        state1 = result.scalar_one()
        assert state1.last_progress == 0.25

        result = await db_session.execute(
            select(SyncState)
            .where(SyncState.user_id == user2.id)
            .where(SyncState.abs_library_item_id == "book1")
        )
        state2 = result.scalar_one()
        assert state2.last_progress == 0.75

        # Verify both clients got update calls
        assert mock_bookwyrm_client.update_progress.call_count == 2

    @pytest.mark.asyncio
    async def test_user_deletion_cascades(self, db_session, user1):
        """Test that deleting a user cascades to mappings and sync states."""
        # Create mapping and sync state
        mapping = BookMapping(
            user_id=user1.id,
            abs_library_item_id="book1",
            bookwyrm_book_id="100",
            confidence_score=0.95,
        )
        db_session.add(mapping)
        await db_session.commit()
        await db_session.refresh(mapping)

        state = SyncState(
            user_id=user1.id,
            abs_library_item_id="book1",
            last_progress=0.5,
            last_sync_time=datetime.now(UTC),
            sync_count=1,
        )
        db_session.add(state)
        await db_session.commit()

        # Delete user
        await db_session.delete(user1)
        await db_session.commit()

        # Verify cascade deletion
        from sqlalchemy import select

        result = await db_session.execute(select(BookMapping))
        assert len(result.scalars().all()) == 0

        result = await db_session.execute(select(SyncState))
        assert len(result.scalars().all()) == 0

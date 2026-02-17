"""
Unit tests for UserConfigManager.

Tests per-user configuration management with caching functionality.
"""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base, User
from src.user_config_pkg.user_config import UserConfig, UserConfigManager


@pytest.fixture
async def db_session():
    """Create in-memory database session for testing."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def sample_user(db_session):
    """Create a sample user for testing."""
    user = User(
        username="test_user",
        abs_password=b"encrypted_abs_password",
        bookwyrm_username="test_bw",
        bookwyrm_password=b"encrypted_bw_password",
        auto_add_books=True,
        pause_detection_minutes=2,
        min_progress_change=5,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
async def sample_user_custom_config(db_session):
    """Create a user with custom configuration."""
    user = User(
        username="custom_user",
        abs_password=b"encrypted_abs_password",
        bookwyrm_username="custom_bw",
        bookwyrm_password=b"encrypted_bw_password",
        auto_add_books=False,
        pause_detection_minutes=10,
        min_progress_change=15,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def config_manager():
    """Create a UserConfigManager instance."""
    return UserConfigManager()


# Test UserConfig Pydantic model


class TestUserConfigModel:
    """Test UserConfig Pydantic model validation."""

    def test_valid_config(self):
        """Test creating valid UserConfig."""
        config = UserConfig(
            user_id=1,
            auto_add_books=True,
            pause_detection_minutes=2,
            min_progress_change=5,
        )
        assert config.user_id == 1
        assert config.auto_add_books is True
        assert config.pause_detection_minutes == 2
        assert config.min_progress_change == 5

    def test_from_attributes(self, sample_user):
        """Test creating UserConfig from User model attributes."""
        config = UserConfig.model_validate(sample_user)
        assert config.user_id == sample_user.id
        assert config.auto_add_books == sample_user.auto_add_books
        assert config.pause_detection_minutes == sample_user.pause_detection_minutes
        assert config.min_progress_change == sample_user.min_progress_change

    def test_invalid_pause_detection_zero(self):
        """Test pause_detection_minutes must be > 0."""
        with pytest.raises(ValueError):
            UserConfig(
                user_id=1,
                auto_add_books=True,
                pause_detection_minutes=0,
                min_progress_change=5,
            )

    def test_invalid_pause_detection_negative(self):
        """Test pause_detection_minutes cannot be negative."""
        with pytest.raises(ValueError):
            UserConfig(
                user_id=1,
                auto_add_books=True,
                pause_detection_minutes=-1,
                min_progress_change=5,
            )

    def test_invalid_min_progress_negative(self):
        """Test min_progress_change cannot be negative."""
        with pytest.raises(ValueError):
            UserConfig(
                user_id=1,
                auto_add_books=True,
                pause_detection_minutes=2,
                min_progress_change=-1,
            )

    def test_invalid_min_progress_over_100(self):
        """Test min_progress_change cannot exceed 100."""
        with pytest.raises(ValueError):
            UserConfig(
                user_id=1,
                auto_add_books=True,
                pause_detection_minutes=2,
                min_progress_change=101,
            )

    def test_min_progress_boundary_0(self):
        """Test min_progress_change can be 0 (edge case)."""
        config = UserConfig(
            user_id=1,
            auto_add_books=True,
            pause_detection_minutes=2,
            min_progress_change=0,
        )
        assert config.min_progress_change == 0

    def test_min_progress_boundary_100(self):
        """Test min_progress_change can be 100 (edge case)."""
        config = UserConfig(
            user_id=1,
            auto_add_books=True,
            pause_detection_minutes=2,
            min_progress_change=100,
        )
        assert config.min_progress_change == 100


# Test get_config


class TestGetConfig:
    """Test UserConfigManager.get_config method."""

    @pytest.mark.asyncio
    async def test_get_config_cache_miss(self, config_manager, sample_user, db_session):
        """Test get_config fetches from DB on cache miss."""
        config = await config_manager.get_config(sample_user.id, db_session)

        assert config.user_id == sample_user.id
        assert config.auto_add_books == sample_user.auto_add_books
        assert config.pause_detection_minutes == sample_user.pause_detection_minutes
        assert config.min_progress_change == sample_user.min_progress_change

    @pytest.mark.asyncio
    async def test_get_config_caches_result(
        self, config_manager, sample_user, db_session
    ):
        """Test get_config caches the result after fetching."""
        await config_manager.get_config(sample_user.id, db_session)

        # Check cache was populated
        assert sample_user.id in config_manager._cache
        cached_config = config_manager._cache[sample_user.id]
        assert cached_config.user_id == sample_user.id

    @pytest.mark.asyncio
    async def test_get_config_cache_hit(self, config_manager, sample_user, db_session):
        """Test get_config returns cached value on cache hit."""
        # First call - cache miss
        config1 = await config_manager.get_config(sample_user.id, db_session)

        # Second call - cache hit
        config2 = await config_manager.get_config(sample_user.id, db_session)

        # Should return same config object
        assert config1 is config2

    @pytest.mark.asyncio
    async def test_get_config_user_not_found(self, config_manager, db_session):
        """Test get_config raises ValueError if user not found."""
        with pytest.raises(ValueError, match="User 999 not found"):
            await config_manager.get_config(999, db_session)

    @pytest.mark.asyncio
    async def test_get_config_multiple_users(
        self, config_manager, sample_user, sample_user_custom_config, db_session
    ):
        """Test get_config handles multiple users correctly."""
        config1 = await config_manager.get_config(sample_user.id, db_session)
        config2 = await config_manager.get_config(
            sample_user_custom_config.id, db_session
        )

        # Both should be cached
        assert sample_user.id in config_manager._cache
        assert sample_user_custom_config.id in config_manager._cache

        # Configs should be different
        assert config1.user_id != config2.user_id
        assert config1.auto_add_books != config2.auto_add_books
        assert config1.pause_detection_minutes != config2.pause_detection_minutes


# Test update_config


class TestUpdateConfig:
    """Test UserConfigManager.update_config method."""

    @pytest.mark.asyncio
    async def test_update_single_field(self, config_manager, sample_user, db_session):
        """Test updating a single configuration field."""
        updated_config = await config_manager.update_config(
            sample_user.id, db_session, auto_add_books=False
        )

        assert updated_config.auto_add_books is False
        assert updated_config.pause_detection_minutes == 2  # Unchanged
        assert updated_config.min_progress_change == 5  # Unchanged

    @pytest.mark.asyncio
    async def test_update_multiple_fields(
        self, config_manager, sample_user, db_session
    ):
        """Test updating multiple configuration fields."""
        updated_config = await config_manager.update_config(
            sample_user.id,
            db_session,
            auto_add_books=False,
            pause_detection_minutes=10,
            min_progress_change=15,
        )

        assert updated_config.auto_add_books is False
        assert updated_config.pause_detection_minutes == 10
        assert updated_config.min_progress_change == 15

    @pytest.mark.asyncio
    async def test_update_persists_to_db(self, config_manager, sample_user, db_session):
        """Test update_config persists changes to database."""
        await config_manager.update_config(
            sample_user.id, db_session, pause_detection_minutes=20
        )

        # Fetch user from DB again
        result = await db_session.execute(select(User).where(User.id == sample_user.id))
        user = result.scalar_one()
        assert user.pause_detection_minutes == 20

    @pytest.mark.asyncio
    async def test_update_invalidates_cache(
        self, config_manager, sample_user, db_session
    ):
        """Test update_config invalidates the cache."""
        # Populate cache
        await config_manager.get_config(sample_user.id, db_session)
        assert sample_user.id in config_manager._cache

        # Update config
        await config_manager.update_config(
            sample_user.id, db_session, auto_add_books=False
        )

        # Cache should be repopulated with new values
        assert sample_user.id in config_manager._cache
        assert config_manager._cache[sample_user.id].auto_add_books is False

    @pytest.mark.asyncio
    async def test_update_returns_updated_config(
        self, config_manager, sample_user, db_session
    ):
        """Test update_config returns the updated configuration."""
        updated_config = await config_manager.update_config(
            sample_user.id, db_session, min_progress_change=25
        )

        assert isinstance(updated_config, UserConfig)
        assert updated_config.min_progress_change == 25

    @pytest.mark.asyncio
    async def test_update_user_not_found(self, config_manager, db_session):
        """Test update_config raises ValueError if user not found."""
        with pytest.raises(ValueError, match="User 999 not found"):
            await config_manager.update_config(999, db_session, auto_add_books=False)

    @pytest.mark.asyncio
    async def test_update_ignores_unknown_fields(
        self, config_manager, sample_user, db_session
    ):
        """Test update_config ignores fields not on User model."""
        # Should not raise error
        updated_config = await config_manager.update_config(
            sample_user.id, db_session, unknown_field="value", auto_add_books=False
        )

        assert updated_config.auto_add_books is False


# Test get_pause_threshold


class TestGetPauseThreshold:
    """Test UserConfigManager.get_pause_threshold method."""

    @pytest.mark.asyncio
    async def test_get_pause_threshold_cached(
        self, config_manager, sample_user, db_session
    ):
        """Test get_pause_threshold returns cached value."""
        await config_manager.get_config(sample_user.id, db_session)

        threshold = config_manager.get_pause_threshold(sample_user.id)
        assert threshold == 2

    @pytest.mark.asyncio
    async def test_get_pause_threshold_custom_value(
        self, config_manager, sample_user_custom_config, db_session
    ):
        """Test get_pause_threshold returns custom user value."""
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        threshold = config_manager.get_pause_threshold(sample_user_custom_config.id)
        assert threshold == 10

    def test_get_pause_threshold_not_cached(self, config_manager):
        """Test get_pause_threshold raises ValueError if not cached."""
        with pytest.raises(
            ValueError, match="User 1 config not cached. Call get_config\\(\\) first."
        ):
            config_manager.get_pause_threshold(1)


# Test get_min_progress_change


class TestGetMinProgressChange:
    """Test UserConfigManager.get_min_progress_change method."""

    @pytest.mark.asyncio
    async def test_get_min_progress_change_cached(
        self, config_manager, sample_user, db_session
    ):
        """Test get_min_progress_change returns cached value."""
        await config_manager.get_config(sample_user.id, db_session)

        min_change = config_manager.get_min_progress_change(sample_user.id)
        assert min_change == 5

    @pytest.mark.asyncio
    async def test_get_min_progress_change_custom_value(
        self, config_manager, sample_user_custom_config, db_session
    ):
        """Test get_min_progress_change returns custom user value."""
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        min_change = config_manager.get_min_progress_change(
            sample_user_custom_config.id
        )
        assert min_change == 15

    def test_get_min_progress_change_not_cached(self, config_manager):
        """Test get_min_progress_change raises ValueError if not cached."""
        with pytest.raises(
            ValueError, match="User 1 config not cached. Call get_config\\(\\) first."
        ):
            config_manager.get_min_progress_change(1)


# Test should_auto_add_books


class TestShouldAutoAddBooks:
    """Test UserConfigManager.should_auto_add_books method."""

    @pytest.mark.asyncio
    async def test_should_auto_add_books_true(
        self, config_manager, sample_user, db_session
    ):
        """Test should_auto_add_books returns True when enabled."""
        await config_manager.get_config(sample_user.id, db_session)

        should_add = config_manager.should_auto_add_books(sample_user.id)
        assert should_add is True

    @pytest.mark.asyncio
    async def test_should_auto_add_books_false(
        self, config_manager, sample_user_custom_config, db_session
    ):
        """Test should_auto_add_books returns False when disabled."""
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        should_add = config_manager.should_auto_add_books(sample_user_custom_config.id)
        assert should_add is False

    def test_should_auto_add_books_not_cached(self, config_manager):
        """Test should_auto_add_books raises ValueError if not cached."""
        with pytest.raises(
            ValueError, match="User 1 config not cached. Call get_config\\(\\) first."
        ):
            config_manager.should_auto_add_books(1)


# Test invalidate_cache


class TestInvalidateCache:
    """Test UserConfigManager.invalidate_cache method."""

    @pytest.mark.asyncio
    async def test_invalidate_removes_from_cache(
        self, config_manager, sample_user, db_session
    ):
        """Test invalidate_cache removes user from cache."""
        await config_manager.get_config(sample_user.id, db_session)
        assert sample_user.id in config_manager._cache

        config_manager.invalidate_cache(sample_user.id)
        assert sample_user.id not in config_manager._cache

    def test_invalidate_not_cached_no_error(self, config_manager):
        """Test invalidate_cache doesn't error if user not cached."""
        # Should not raise error
        config_manager.invalidate_cache(999)

    @pytest.mark.asyncio
    async def test_invalidate_only_affects_specific_user(
        self, config_manager, sample_user, sample_user_custom_config, db_session
    ):
        """Test invalidate_cache only removes specific user."""
        await config_manager.get_config(sample_user.id, db_session)
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        config_manager.invalidate_cache(sample_user.id)

        assert sample_user.id not in config_manager._cache
        assert sample_user_custom_config.id in config_manager._cache


# Test clear_cache


class TestClearCache:
    """Test UserConfigManager.clear_cache method."""

    @pytest.mark.asyncio
    async def test_clear_cache_removes_all(
        self, config_manager, sample_user, sample_user_custom_config, db_session
    ):
        """Test clear_cache removes all cached configs."""
        await config_manager.get_config(sample_user.id, db_session)
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        assert len(config_manager._cache) == 2

        config_manager.clear_cache()

        assert len(config_manager._cache) == 0

    def test_clear_cache_empty_cache(self, config_manager):
        """Test clear_cache works on empty cache."""
        # Should not raise error
        config_manager.clear_cache()
        assert len(config_manager._cache) == 0


# Integration tests


class TestIntegration:
    """Integration tests for UserConfigManager."""

    @pytest.mark.asyncio
    async def test_full_workflow(self, config_manager, sample_user, db_session):
        """Test complete workflow: get, use, update, invalidate."""
        # Get config
        config = await config_manager.get_config(sample_user.id, db_session)
        assert config.auto_add_books is True

        # Use cached values
        should_add = config_manager.should_auto_add_books(sample_user.id)
        assert should_add is True

        # Update config
        updated_config = await config_manager.update_config(
            sample_user.id, db_session, auto_add_books=False
        )
        assert updated_config.auto_add_books is False

        # Verify cache was updated
        should_add = config_manager.should_auto_add_books(sample_user.id)
        assert should_add is False

    @pytest.mark.asyncio
    async def test_concurrent_user_configs(
        self, config_manager, sample_user, sample_user_custom_config, db_session
    ):
        """Test managing multiple user configs concurrently."""
        await config_manager.get_config(sample_user.id, db_session)
        await config_manager.get_config(sample_user_custom_config.id, db_session)

        # Both should be cached independently
        threshold1 = config_manager.get_pause_threshold(sample_user.id)
        threshold2 = config_manager.get_pause_threshold(sample_user_custom_config.id)

        assert threshold1 == 2
        assert threshold2 == 10

        # Update one shouldn't affect the other
        await config_manager.update_config(
            sample_user.id, db_session, pause_detection_minutes=30
        )

        threshold1_updated = config_manager.get_pause_threshold(sample_user.id)
        threshold2_unchanged = config_manager.get_pause_threshold(
            sample_user_custom_config.id
        )

        assert threshold1_updated == 30
        assert threshold2_unchanged == 10

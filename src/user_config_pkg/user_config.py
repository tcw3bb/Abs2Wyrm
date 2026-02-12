"""
Per-user configuration manager with caching.

Provides user-specific sync settings with simple in-memory caching
for performance optimization.
"""

import logging
from typing import Any, Dict

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import User


class UserConfig(BaseModel):
    """User-specific sync configuration."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    user_id: int = Field(alias="id")
    auto_add_books: bool
    pause_detection_minutes: int = Field(gt=0)
    min_progress_change: int = Field(ge=0, le=100)


class UserConfigManager:
    """Manages per-user sync configuration with caching."""

    def __init__(self) -> None:
        self._cache: Dict[int, UserConfig] = {}
        self.logger = logging.getLogger(__name__)

    async def get_config(self, user_id: int, session: AsyncSession) -> UserConfig:
        """
        Get configuration for a user.

        Checks cache first, fetches from DB if not cached.

        Args:
            user_id: User ID to get config for
            session: Database session

        Returns:
            UserConfig for the user

        Raises:
            ValueError: If user not found
        """
        # Check cache
        if user_id in self._cache:
            self.logger.debug(f"Cache hit for user {user_id}")
            return self._cache[user_id]

        # Fetch from database
        self.logger.debug(f"Cache miss for user {user_id}, fetching from DB")
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            raise ValueError(f"User {user_id} not found")

        # Create config and cache it (use model_validate for ORM objects)
        config = UserConfig.model_validate(user)
        self._cache[user_id] = config
        return config

    async def update_config(
        self, user_id: int, session: AsyncSession, **kwargs: Any
    ) -> UserConfig:
        """
        Update user configuration.

        Updates database and invalidates cache.

        Args:
            user_id: User ID
            session: Database session
            **kwargs: Fields to update (auto_add_books, pause_detection_minutes,
                     min_progress_change)

        Returns:
            Updated UserConfig

        Raises:
            ValueError: If user not found
        """
        result = await session.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()

        if not user:
            raise ValueError(f"User {user_id} not found")

        # Update fields
        for key, value in kwargs.items():
            if hasattr(user, key):
                setattr(user, key, value)

        await session.commit()
        await session.refresh(user)

        # Invalidate cache
        self.invalidate_cache(user_id)

        # Return updated config (will be re-cached on next get)
        return await self.get_config(user_id, session)

    def get_pause_threshold(self, user_id: int) -> int:
        """
        Get pause detection threshold for user.

        Returns cached value. Must call get_config() first.

        Args:
            user_id: User ID

        Returns:
            Pause detection threshold in minutes

        Raises:
            ValueError: If user config not cached
        """
        if user_id not in self._cache:
            raise ValueError(
                f"User {user_id} config not cached. Call get_config() first."
            )
        return self._cache[user_id].pause_detection_minutes

    def get_min_progress_change(self, user_id: int) -> int:
        """
        Get minimum progress change threshold for user.

        Returns cached value. Must call get_config() first.

        Args:
            user_id: User ID

        Returns:
            Minimum progress change threshold (0-100)

        Raises:
            ValueError: If user config not cached
        """
        if user_id not in self._cache:
            raise ValueError(
                f"User {user_id} config not cached. Call get_config() first."
            )
        return self._cache[user_id].min_progress_change

    def should_auto_add_books(self, user_id: int) -> bool:
        """
        Check if user has auto-add enabled.

        Returns cached value. Must call get_config() first.

        Args:
            user_id: User ID

        Returns:
            True if auto-add is enabled

        Raises:
            ValueError: If user config not cached
        """
        if user_id not in self._cache:
            raise ValueError(
                f"User {user_id} config not cached. Call get_config() first."
            )
        return self._cache[user_id].auto_add_books

    def invalidate_cache(self, user_id: int) -> None:
        """
        Invalidate cached config for a user.

        Args:
            user_id: User ID to invalidate
        """
        if user_id in self._cache:
            self.logger.debug(f"Invalidating cache for user {user_id}")
            del self._cache[user_id]

    def clear_cache(self) -> None:
        """Clear all cached configs."""
        self.logger.debug("Clearing all cached configs")
        self._cache.clear()

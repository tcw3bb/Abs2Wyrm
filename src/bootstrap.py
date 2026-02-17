"""
Bootstrap functions for application initialization.

Handles initial setup tasks like creating default users from environment variables.
"""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import Settings
from src.database.encryption import encrypt_password
from src.database.models import User

logger = logging.getLogger(__name__)


async def create_default_user_if_needed(
    session: AsyncSession, settings: Settings
) -> None:
    """
    Create default user from environment variables if configured and doesn't exist.

    Checks for DEFAULT_USER_* environment variables and creates a user account
    if the username doesn't already exist in the database.

    Args:
        session: Database session
        settings: Application settings with default user configuration

    Returns:
        None
    """
    # Check if default user is configured
    if not settings.default_user_username:
        logger.debug("No default user configured (DEFAULT_USER_USERNAME not set)")
        return

    if not settings.default_user_bookwyrm_username:
        logger.warning(
            "DEFAULT_USER_USERNAME set but DEFAULT_USER_BOOKWYRM_USERNAME missing - skipping"
        )
        return

    if not settings.default_user_bookwyrm_password:
        logger.warning(
            "DEFAULT_USER_USERNAME set but DEFAULT_USER_BOOKWYRM_PASSWORD missing - skipping"
        )
        return

    # Check authentication method (must have either API key or password)
    if not settings.default_user_abs_api_key and not settings.default_user_abs_password:
        logger.warning(
            "DEFAULT_USER_USERNAME set but neither DEFAULT_USER_ABS_API_KEY "
            "nor DEFAULT_USER_ABS_PASSWORD provided - skipping"
        )
        return

    # Check if user already exists
    stmt = select(User).where(User.username == settings.default_user_username)
    result = await session.execute(stmt)
    existing_user = result.scalar_one_or_none()

    if existing_user:
        logger.info(
            f"Default user '{settings.default_user_username}' already exists - skipping creation"
        )
        return

    # Create the default user
    try:
        # Encrypt credentials
        encrypted_abs_password = None
        encrypted_abs_api_key = None

        if settings.default_user_abs_password:
            encrypted_abs_password = encrypt_password(
                settings.default_user_abs_password
            )

        if settings.default_user_abs_api_key:
            encrypted_abs_api_key = encrypt_password(settings.default_user_abs_api_key)

        encrypted_bw_password = encrypt_password(
            settings.default_user_bookwyrm_password
        )

        # Create user instance
        user = User(
            username=settings.default_user_username,
            abs_password=encrypted_abs_password,
            abs_api_key=encrypted_abs_api_key,
            bookwyrm_username=settings.default_user_bookwyrm_username,
            bookwyrm_password=encrypted_bw_password,
            is_active=True,
        )

        # Add to database
        session.add(user)
        await session.commit()
        await session.refresh(user)

        logger.info(
            f"Created default user: {user.username} (ID: {user.id}, "
            f"BookWyrm: {user.bookwyrm_username})"
        )

    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to create default user: {e}", exc_info=True)
        # Don't raise - allow application to start even if default user creation fails

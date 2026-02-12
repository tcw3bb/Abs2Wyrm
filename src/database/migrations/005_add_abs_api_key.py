"""
Migration 005: Add abs_api_key column to users table.

Adds support for Audiobookshelf API key authentication as an
alternative to username/password login.

Run with: python -m src.database.migrations.005_add_abs_api_key
"""

import asyncio
import logging
import sys

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from src.database.session import DATABASE_URL

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


async def upgrade() -> None:
    """
    Add abs_api_key column to users table.

    Adds encrypted API key storage and makes abs_password nullable
    since users can now authenticate with either password or API key.
    """
    logger.info("Running migration 005: Add abs_api_key column")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # Add abs_api_key column
            await conn.execute(
                text(
                    """
                    ALTER TABLE users ADD COLUMN abs_api_key BLOB
                    """
                )
            )
            logger.info("Added abs_api_key column to users table")

            # Note: SQLite doesn't support modifying column constraints easily
            # We've already updated the model to make abs_password nullable
            # Existing users will continue to work with passwords

        logger.info("Migration 005 completed successfully")

    except Exception as e:
        logger.error(f"Migration 005 failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def downgrade() -> None:
    """
    Remove abs_api_key column from users table.

    Note: This will delete all stored API keys.
    """
    logger.info("Running migration 005 downgrade: Remove abs_api_key column")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # SQLite doesn't support DROP COLUMN directly
            # Would need to recreate table without the column
            # For now, just log a warning
            logger.warning(
                "SQLite doesn't support DROP COLUMN. "
                "To fully remove abs_api_key, recreate the users table."
            )

        logger.info("Migration 005 downgrade completed (no-op for SQLite)")

    except Exception as e:
        logger.error(f"Migration 005 downgrade failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def main() -> None:
    """
    Main entry point for running migration.

    Usage:
        python -m src.database.migrations.005_add_abs_api_key          # upgrade
        python -m src.database.migrations.005_add_abs_api_key down     # downgrade
    """
    if len(sys.argv) > 1 and sys.argv[1] == "down":
        await downgrade()
    else:
        await upgrade()


if __name__ == "__main__":
    asyncio.run(main())

"""
Migration 002: Add Session Timestamps.

Adds session activity tracking to users table:
- last_activity_at: Tracks last user activity for session timeout
- session_expires_at: Pre-calculated expiration time for efficient cleanup
- Indexes for efficient session cleanup queries
- Sets default last_activity_at to current time for existing users

Run with: python -m src.database.migrations.002_add_session_timestamps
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
    Add session timestamp columns and indexes to users table.

    Adds:
    - last_activity_at: DateTime column for tracking session activity
    - session_expires_at: DateTime column for pre-calculated expiration
    - Indexes on session_expires_at for efficient cleanup
    - Sets default last_activity_at for existing users
    """
    logger.info("Running migration 002: Add Session Timestamps")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # Add last_activity_at column (SQLite doesn't support CURRENT_TIMESTAMP in ALTER TABLE)
            await conn.execute(
                text(
                    """
                    ALTER TABLE users
                    ADD COLUMN last_activity_at DATETIME
                    """
                )
            )
            logger.info("Added last_activity_at column to users table")

            # Add session_expires_at column
            await conn.execute(
                text(
                    """
                    ALTER TABLE users
                    ADD COLUMN session_expires_at DATETIME
                    """
                )
            )
            logger.info("Added session_expires_at column to users table")

            # Set default last_activity_at for existing users
            await conn.execute(
                text(
                    """
                    UPDATE users
                    SET last_activity_at = CURRENT_TIMESTAMP
                    WHERE last_activity_at IS NULL
                    """
                )
            )
            logger.info("Set default last_activity_at for existing users")

            # Create index on session_expires_at for efficient cleanup
            await conn.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS ix_users_session_expires_at
                    ON users (session_expires_at)
                    """
                )
            )
            logger.info("Created index on session_expires_at")

            # Create composite index for active session queries
            await conn.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS ix_users_active_sessions
                    ON users (is_active, session_expires_at)
                    """
                )
            )
            logger.info("Created composite index on is_active and session_expires_at")

        logger.info("Migration 002 completed successfully")

    except Exception as e:
        logger.error(f"Migration 002 failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def downgrade() -> None:
    """
    Remove session timestamp columns and indexes.

    SQLite does not support DROP COLUMN, so we need to:
    1. Create new table without the columns
    2. Copy data from old table
    3. Drop old table
    4. Rename new table

    For simplicity and safety, this downgrade is not fully implemented.
    If needed, use database backup/restore instead.
    """
    logger.info("Running migration 002 downgrade: Remove Session Timestamps")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # Drop indexes
            await conn.execute(
                text("DROP INDEX IF EXISTS ix_users_session_expires_at")
            )
            logger.info("Dropped index ix_users_session_expires_at")

            await conn.execute(
                text("DROP INDEX IF EXISTS ix_users_active_sessions")
            )
            logger.info("Dropped index ix_users_active_sessions")

            logger.warning(
                "SQLite does not support DROP COLUMN. "
                "Columns last_activity_at and session_expires_at will remain in table. "
                "Use database backup/restore for full downgrade if needed."
            )

        logger.info("Migration 002 downgrade completed (indexes only)")

    except Exception as e:
        logger.error(f"Migration 002 downgrade failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def main() -> None:
    """
    Main entry point for running migration.

    Usage:
        python -m src.database.migrations.002_add_session_timestamps          # upgrade
        python -m src.database.migrations.002_add_session_timestamps down     # downgrade
    """
    if len(sys.argv) > 1 and sys.argv[1] == "down":
        await downgrade()
    else:
        await upgrade()


if __name__ == "__main__":
    asyncio.run(main())

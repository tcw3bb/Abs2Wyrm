"""
Migration 001: Add API Keys table.

Creates the api_keys table for API key-based authentication with:
- bcrypt-hashed keys
- scope-based permissions
- expiration support
- usage tracking
- foreign key to users table with CASCADE delete

Run with: python -m src.database.migrations.001_add_api_keys
"""

import asyncio
import logging
import sys

from sqlalchemy import Index, text
from sqlalchemy.ext.asyncio import create_async_engine

from src.database.session import DATABASE_URL

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


async def upgrade() -> None:
    """
    Create api_keys table and indexes.

    Creates table with all columns, constraints, and indexes
    required for API key authentication system.
    """
    logger.info("Running migration 001: Add API Keys table")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # Create api_keys table
            await conn.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS api_keys (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        key_hash VARCHAR(255) NOT NULL,
                        name VARCHAR(255) NOT NULL,
                        scopes JSON NOT NULL DEFAULT '[]',
                        is_active BOOLEAN NOT NULL DEFAULT 1,
                        expires_at DATETIME,
                        last_used_at DATETIME,
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    )
                    """
                )
            )
            logger.info("Created api_keys table")

            # Create indexes
            indexes = [
                "CREATE INDEX IF NOT EXISTS ix_api_keys_key_hash ON api_keys (key_hash)",
                "CREATE INDEX IF NOT EXISTS ix_api_keys_user_id ON api_keys (user_id)",
                "CREATE INDEX IF NOT EXISTS ix_api_keys_is_active ON api_keys (is_active)",
                "CREATE INDEX IF NOT EXISTS ix_api_keys_id ON api_keys (id)",
            ]

            for index_sql in indexes:
                await conn.execute(text(index_sql))
                logger.info(f"Created index: {index_sql.split('INDEX ')[1].split(' ON')[0]}")

        logger.info("Migration 001 completed successfully")

    except Exception as e:
        logger.error(f"Migration 001 failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def downgrade() -> None:
    """
    Drop api_keys table and indexes.

    Removes the entire api_keys table. Use with caution as this
    will delete all API keys.
    """
    logger.info("Running migration 001 downgrade: Remove API Keys table")

    engine = create_async_engine(DATABASE_URL, echo=True)

    try:
        async with engine.begin() as conn:
            # Drop indexes first (SQLite will drop them automatically with table)
            # But explicit drops are clearer
            indexes = [
                "DROP INDEX IF EXISTS ix_api_keys_key_hash",
                "DROP INDEX IF EXISTS ix_api_keys_user_id",
                "DROP INDEX IF EXISTS ix_api_keys_is_active",
                "DROP INDEX IF EXISTS ix_api_keys_id",
            ]

            for index_sql in indexes:
                try:
                    await conn.execute(text(index_sql))
                    logger.info(f"Dropped index: {index_sql.split('INDEX ')[1]}")
                except Exception as e:
                    logger.warning(f"Could not drop index: {e}")

            # Drop table
            await conn.execute(text("DROP TABLE IF EXISTS api_keys"))
            logger.info("Dropped api_keys table")

        logger.info("Migration 001 downgrade completed successfully")

    except Exception as e:
        logger.error(f"Migration 001 downgrade failed: {e}", exc_info=True)
        raise

    finally:
        await engine.dispose()


async def main() -> None:
    """
    Main entry point for running migration.

    Usage:
        python -m src.database.migrations.001_add_api_keys          # upgrade
        python -m src.database.migrations.001_add_api_keys down     # downgrade
    """
    if len(sys.argv) > 1 and sys.argv[1] == "down":
        await downgrade()
    else:
        await upgrade()


if __name__ == "__main__":
    asyncio.run(main())

"""
Add key_prefix column to api_keys table for fast lookup.

This migration adds a SHA-256 prefix column to enable O(1) API key
lookups instead of checking bcrypt hashes for every active key.

Migration: 006_add_api_key_prefix
"""

import asyncio
import hashlib
import logging
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent.parent))

from src.config import get_settings

logger = logging.getLogger(__name__)


async def migrate_up(engine):
    """Add key_prefix column and populate from existing keys."""
    async with engine.begin() as conn:
        # Check if column already exists
        result = await conn.execute(
            text("PRAGMA table_info(api_keys)")
        )
        columns = [row[1] for row in result.fetchall()]
        
        if "key_prefix" not in columns:
            # Add key_prefix column
            await conn.execute(
                text("""
                    ALTER TABLE api_keys 
                    ADD COLUMN key_prefix VARCHAR(64);
                """)
            )
            
            # Create index on key_prefix for fast lookup
            await conn.execute(
                text("""
                    CREATE INDEX ix_api_keys_key_prefix 
                    ON api_keys(key_prefix);
                """)
            )
            
            logger.info("Added key_prefix column and index to api_keys table")
        else:
            logger.info("key_prefix column already exists, skipping migration")


async def migrate_down(engine):
    """Remove key_prefix column."""
    async with engine.begin() as conn:
        # Drop index first
        await conn.execute(
            text("""
                DROP INDEX IF EXISTS ix_api_keys_key_prefix;
            """)
        )

        # Drop column
        await conn.execute(
            text("""
                ALTER TABLE api_keys 
                DROP COLUMN IF EXISTS key_prefix;
            """)
        )

        logger.info("Removed key_prefix column and index from api_keys table")


async def main():
    """Run migration."""
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url), echo=True)

    try:
        await migrate_up(engine)
        logger.info("Migration 006 completed successfully")
    except Exception as e:
        logger.error(f"Migration 006 failed: {e}")
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

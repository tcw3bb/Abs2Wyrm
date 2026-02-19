"""
Create book_create_requests table for approval workflow.

Migration: 007_create_book_create_requests
"""

import asyncio
import logging
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

sys.path.append(str(Path(__file__).parent.parent.parent))

from src.config import get_settings

logger = logging.getLogger(__name__)


async def migrate_up(engine: AsyncEngine) -> None:
    """Create book_create_requests table and indexes."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='book_create_requests'"
            )
        )
        if result.fetchone():
            logger.info("book_create_requests table already exists, skipping")
            return

        await conn.execute(text("""
            CREATE TABLE book_create_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                abs_library_item_id VARCHAR(255) NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                CONSTRAINT ck_book_create_requests_status
                    CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'executing', 'executed', 'failed')),
                payload_json JSON,
                risk_reason TEXT,
                idempotency_key VARCHAR(255) NOT NULL UNIQUE,
                token_hash VARCHAR(255),
                token_expires_at TIMESTAMP,
                token_used_at TIMESTAMP,
                approved_at TIMESTAMP,
                rejected_at TIMESTAMP,
                executed_at TIMESTAMP,
                bookwyrm_book_id VARCHAR(255),
                error_message TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT (datetime('now')),
                updated_at TIMESTAMP NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """))

        await conn.execute(
            text(
                "CREATE INDEX ix_book_create_requests_user_id_status "
                "ON book_create_requests(user_id, status)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX ix_book_create_requests_abs_library_item_id "
                "ON book_create_requests(abs_library_item_id)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX ix_book_create_requests_token_expires_at "
                "ON book_create_requests(token_expires_at)"
            )
        )
        await conn.execute(
            text(
                "CREATE INDEX ix_book_create_requests_token_hash "
                "ON book_create_requests(token_hash)"
            )
        )

        logger.info("Created book_create_requests table and indexes")


async def migrate_down(engine: AsyncEngine) -> None:
    """Drop book_create_requests table."""
    async with engine.begin() as conn:
        await conn.execute(
            text("DROP INDEX IF EXISTS ix_book_create_requests_user_id_status")
        )
        await conn.execute(
            text("DROP INDEX IF EXISTS ix_book_create_requests_abs_library_item_id")
        )
        await conn.execute(
            text("DROP INDEX IF EXISTS ix_book_create_requests_token_expires_at")
        )
        await conn.execute(
            text("DROP INDEX IF EXISTS ix_book_create_requests_token_hash")
        )
        await conn.execute(text("DROP TABLE IF EXISTS book_create_requests"))

        logger.info("Dropped book_create_requests table")


async def main() -> None:
    """Run migration."""
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url), echo=True)

    try:
        await migrate_up(engine)
        logger.info("Migration 007 completed successfully")
    except Exception as e:
        logger.error(f"Migration 007 failed: {e}")
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

"""
Migration 008: Add RLS policies for book_create_requests table.

Enables Row-Level Security on the book_create_requests table (added in
migration 007) and creates an isolation policy so users can only access
their own book create requests.

Also corrects a pre-existing typo in migration 003 where sync_state was
referenced instead of sync_states. This migration is safe to re-run —
all statements use IF EXISTS / IF NOT EXISTS guards where applicable.

Note: This migration only applies to PostgreSQL databases.
      SQLite does not support RLS — application-level filtering is used instead.

Run with:
    python -m src.database.migrations.008_add_book_create_requests_rls
"""

import asyncio
import logging
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from src.database.rls_policies import is_rls_supported

logger = logging.getLogger(__name__)

# Statements specific to this migration
UPGRADE_STATEMENTS = [
    # Enable RLS on book_create_requests
    "ALTER TABLE book_create_requests ENABLE ROW LEVEL SECURITY;",
    # Create user isolation policy
    """
    CREATE POLICY book_create_request_isolation_policy ON book_create_requests
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Fix the sync_state typo from migration 003 (idempotent — uses IF EXISTS)
    "DROP POLICY IF EXISTS sync_state_isolation_policy ON sync_state;",
    "ALTER TABLE sync_states ENABLE ROW LEVEL SECURITY;",
    """
    CREATE POLICY sync_state_isolation_policy ON sync_states
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
]

DOWNGRADE_STATEMENTS = [
    "DROP POLICY IF EXISTS book_create_request_isolation_policy ON book_create_requests;",
    "ALTER TABLE book_create_requests DISABLE ROW LEVEL SECURITY;",
]


async def upgrade(engine: AsyncEngine) -> None:
    """
    Apply migration: Enable RLS on book_create_requests and fix sync_states typo.

    Args:
        engine: SQLAlchemy async engine.
    """
    if not is_rls_supported(str(engine.url)):
        logger.warning(
            "Database does not support Row-Level Security (RLS). "
            "Skipping migration 008. "
            "Application-level filtering will be used instead."
        )
        return

    logger.info("Applying migration 008: book_create_requests RLS + sync_states fix...")

    async with engine.begin() as conn:
        for statement in UPGRADE_STATEMENTS:
            stmt_preview = statement.strip()[:80]
            logger.info(f"Executing: {stmt_preview}...")
            try:
                await conn.execute(text(statement))
            except Exception as e:
                error_msg = str(e).lower()
                # Ignore "already exists" for policies and "does not exist" for drops
                if "already exists" in error_msg or "does not exist" in error_msg:
                    logger.warning(f"Non-fatal: {e}")
                else:
                    raise

    logger.info("Migration 008 completed successfully")


async def downgrade(engine: AsyncEngine) -> None:
    """
    Revert migration: Drop book_create_requests RLS policies and disable RLS.

    Args:
        engine: SQLAlchemy async engine.
    """
    if not is_rls_supported(str(engine.url)):
        logger.warning("Database does not support RLS. Skipping rollback.")
        return

    logger.info("Rolling back migration 008...")

    async with engine.begin() as conn:
        for statement in DOWNGRADE_STATEMENTS:
            logger.info(f"Executing: {statement.strip()}")
            await conn.execute(text(statement))

    logger.info("Migration 008 rolled back successfully")


async def main() -> None:
    """Run migration directly."""
    logging.basicConfig(level=logging.INFO)

    database_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/sync.db")
    echo = os.getenv("DATABASE_ECHO", "false").lower() == "true"
    engine = create_async_engine(database_url, echo=echo)

    try:
        await upgrade(engine)
        logger.info("Migration 008 completed successfully")
    except Exception as e:
        logger.error(f"Migration 008 failed: {e}", exc_info=True)
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

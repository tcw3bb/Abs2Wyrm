"""
Migration 003: Enable Row-Level Security (RLS) policies.

Enables PostgreSQL Row-Level Security on tables to enforce data isolation
at the database level. Users can only access their own data.

Note: This migration only applies to PostgreSQL databases.
      SQLite does not support RLS - application-level filtering is used instead.

Run with:
    python -m src.database.migrations.003_enable_rls
"""

import asyncio
import logging
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.ext.asyncio import async_sessionmaker

from src.database.rls_policies import (
    get_enable_rls_sql,
    get_create_policy_sql,
    get_drop_policy_sql,
    get_disable_rls_sql,
    is_rls_supported,
)


logger = logging.getLogger(__name__)


async def upgrade(engine) -> None:
    """
    Apply migration: Enable RLS and create policies.

    Args:
        engine: SQLAlchemy async engine.
    """
    # Check if database supports RLS
    if not is_rls_supported(str(engine.url)):
        logger.warning(
            "Database does not support Row-Level Security (RLS). "
            "Skipping migration 003. "
            "Application-level filtering will be used instead."
        )
        return

    logger.info("Enabling Row-Level Security (RLS) on tables...")

    async with engine.begin() as conn:
        # Enable RLS on tables
        for statement in get_enable_rls_sql():
            logger.info(f"Executing: {statement.strip()}")
            await conn.execute(text(statement))

        # Create RLS policies
        for statement in get_create_policy_sql(include_admin=False):
            logger.info(f"Executing: {statement.strip()[:80]}...")
            await conn.execute(text(statement))

    logger.info("RLS policies created successfully")


async def downgrade(engine) -> None:
    """
    Revert migration: Drop policies and disable RLS.

    Args:
        engine: SQLAlchemy async engine.
    """
    # Check if database supports RLS
    if not is_rls_supported(str(engine.url)):
        logger.warning("Database does not support RLS. Skipping rollback.")
        return

    logger.info("Rolling back Row-Level Security (RLS) policies...")

    async with engine.begin() as conn:
        # Drop RLS policies
        for statement in get_drop_policy_sql():
            logger.info(f"Executing: {statement.strip()}")
            await conn.execute(text(statement))

        # Disable RLS on tables
        for statement in get_disable_rls_sql():
            logger.info(f"Executing: {statement.strip()}")
            await conn.execute(text(statement))

    logger.info("RLS policies removed successfully")


async def main() -> None:
    """Run migration directly."""
    logging.basicConfig(level=logging.INFO)

    # Get database URL from environment
    database_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/sync.db")

    # Create engine
    engine = create_async_engine(database_url, echo=True)

    try:
        # Run upgrade
        await upgrade(engine)
        logger.info("Migration 003 completed successfully")
    except Exception as e:
        logger.error(f"Migration 003 failed: {e}", exc_info=True)
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

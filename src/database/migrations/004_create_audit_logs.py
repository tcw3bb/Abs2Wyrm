"""
Migration 004: Create audit logs table.

Creates a table for storing audit logs of security-relevant events like
authentication attempts, permission changes, and data modifications.

Run with:
    python -m src.database.migrations.004_create_audit_logs
"""

import asyncio
import logging
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

logger = logging.getLogger(__name__)


# SQL to create audit_logs table
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    user_id INTEGER,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id INTEGER,
    ip_address VARCHAR(45),
    user_agent VARCHAR(500),
    request_id VARCHAR(50),
    status VARCHAR(20) NOT NULL,
    details TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);
"""

# SQL to create indexes
CREATE_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_timestamp ON audit_logs(timestamp);",
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_user_id ON audit_logs(user_id);",
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs(action);",
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_request_id ON audit_logs(request_id);",
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_resource ON audit_logs(resource_type, resource_id);",
]

# SQL to drop table (for rollback)
DROP_TABLE_SQL = "DROP TABLE IF EXISTS audit_logs;"


async def upgrade(engine: AsyncEngine) -> None:
    """
    Apply migration: Create audit_logs table.

    Args:
        engine: SQLAlchemy async engine.
    """
    logger.info("Creating audit_logs table...")

    async with engine.begin() as conn:
        # Create table
        logger.info("Creating table: audit_logs")
        await conn.execute(text(CREATE_TABLE_SQL))

        # Create indexes
        for index_sql in CREATE_INDEXES_SQL:
            logger.info(f"Creating index: {index_sql.strip()[:60]}...")
            await conn.execute(text(index_sql))

    logger.info("audit_logs table created successfully")


async def downgrade(engine: AsyncEngine) -> None:
    """
    Revert migration: Drop audit_logs table.

    Args:
        engine: SQLAlchemy async engine.
    """
    logger.info("Dropping audit_logs table...")

    async with engine.begin() as conn:
        await conn.execute(text(DROP_TABLE_SQL))

    logger.info("audit_logs table dropped successfully")


async def main() -> None:
    """Run migration directly."""
    logging.basicConfig(level=logging.INFO)

    # Get database URL from environment
    database_url = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/sync.db")

    # Create engine
    engine = create_async_engine(database_url, echo=False)

    try:
        # Run upgrade
        await upgrade(engine)
        logger.info("Migration 004 completed successfully")
    except Exception as e:
        logger.error(f"Migration 004 failed: {e}", exc_info=True)
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

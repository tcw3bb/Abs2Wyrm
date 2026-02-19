"""
Database session management.

Provides async session factory and database initialization for SQLAlchemy.
"""

import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.database.models import Base

logger = logging.getLogger(__name__)


# Database configuration - use DATABASE_URL from environment or Settings
# This allows PostgreSQL support with RLS while maintaining SQLite default
def get_database_url() -> str:
    """Get database URL from environment or use default SQLite path."""
    # First check for explicit DATABASE_URL
    db_url = os.getenv("DATABASE_URL")
    if db_url:
        return db_url

    # Fall back to DATABASE_PATH for backward compatibility
    db_path = os.getenv("DATABASE_PATH", "./data/sync.db")
    return f"sqlite+aiosqlite:///{db_path}"


DATABASE_URL = get_database_url()

# Get query timeout from environment (default: 30 seconds)
QUERY_TIMEOUT = int(os.getenv("DB_QUERY_TIMEOUT_SECONDS", "30"))

# Create async engine with appropriate configuration
_engine_kwargs: dict[str, Any] = {
    "echo": os.getenv("DATABASE_ECHO", "false").lower() == "true",
}

# SQLite-specific configuration
if "sqlite" in DATABASE_URL.lower():
    _engine_kwargs["connect_args"] = {"timeout": QUERY_TIMEOUT}
else:
    # PostgreSQL and other databases - use connection pooling
    _engine_kwargs.update(
        {
            "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
            "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
            "pool_timeout": QUERY_TIMEOUT,
            "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "3600")),
        }
    )

engine = create_async_engine(DATABASE_URL, **_engine_kwargs)

# Create async session factory with execution options
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def init_db() -> None:
    """
    Initialize database by creating all tables.

    Creates all tables defined in models.py if they don't exist.
    Handles existing indexes gracefully.

    Raises:
        SQLAlchemyError: If database initialization fails (non-index errors).
    """
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, checkfirst=True)
        logger.info("Database initialized successfully")
    except SQLAlchemyError as e:
        # Check if error is about existing indexes (non-fatal)
        error_msg = str(e).lower()
        if "already exists" in error_msg and (
            "index" in error_msg or "unique constraint" in error_msg
        ):
            logger.warning(f"Database objects already exist (non-fatal): {e}")
            # Don't raise - this is expected when restarting
        else:
            logger.error(f"Database initialization failed: {e}")
            raise


async def close_db() -> None:
    """
    Close database connections and dispose engine.

    Should be called during application shutdown.
    """
    try:
        await engine.dispose()
        logger.info("Database connections closed")
    except Exception as e:
        logger.error(f"Error closing database: {e}")


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency for FastAPI to get database session.

    Provides async context manager for database sessions with
    automatic commit/rollback and error handling.

    Yields:
        AsyncSession: Database session.

    Raises:
        SQLAlchemyError: If database operations fail.

    Example:
        async with get_db() as session:
            user = await session.get(User, user_id)
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Database error: {e}")
            raise
        except Exception as e:
            await session.rollback()
            logger.error(f"Unexpected error during database operation: {e}")
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """Context manager wrapper for non-FastAPI usage."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except SQLAlchemyError as e:
            await session.rollback()
            logger.error(f"Database error: {e}")
            raise
        except Exception as e:
            await session.rollback()
            logger.error(f"Unexpected error during database operation: {e}")
            raise
        finally:
            await session.close()


async def set_rls_user_context(
    session: AsyncSession,
    user_id: int,
    is_admin: bool = False,
) -> None:
    """
    Set Row-Level Security (RLS) session variables for PostgreSQL.

    Sets app.current_user_id and app.is_admin session variables to enable
    RLS policies. These variables are used by RLS policies to filter data.

    Note: This only applies to PostgreSQL. SQLite does not support RLS.

    Args:
        session: Database session.
        user_id: Current user ID.
        is_admin: Whether user is admin (default: False).

    Example:
        async with get_db() as session:
            await set_rls_user_context(session, user_id=42)
            # Now all queries are filtered by user_id
            users = await session.query(User).all()
    """
    # Check if using PostgreSQL
    bind = session.bind
    if (
        bind
        and hasattr(bind, "url")
        and "postgresql" in str(getattr(bind, "url", "")).lower()
    ):
        try:
            # Set user context (use SET LOCAL within transaction)
            await session.execute(
                text("SET LOCAL app.current_user_id = :user_id"),
                {"user_id": user_id},
            )

            # Set admin flag
            await session.execute(
                text("SET LOCAL app.is_admin = :is_admin"),
                {"is_admin": is_admin},
            )

            logger.debug(f"RLS context set: user_id={user_id}, is_admin={is_admin}")
        except Exception as e:
            logger.warning(f"Failed to set RLS context: {e}")
    else:
        # SQLite doesn't support RLS - application-level filtering required
        pass


@asynccontextmanager
async def get_db_with_user_context(
    user_id: int | None = None,
    is_admin: bool = False,
) -> AsyncGenerator[AsyncSession, None]:
    """
    Get database session with RLS user context pre-configured.

    Convenience wrapper around get_db() that automatically sets RLS
    session variables for the current user.

    Args:
        user_id: Current user ID (optional).
        is_admin: Whether user is admin (default: False).

    Yields:
        AsyncSession: Database session with user context set.

    Example:
        async with get_db_with_user_context(user_id=42) as session:
            # Queries are automatically filtered by user_id
            mappings = await session.query(BookMapping).all()
    """
    async with get_db_context() as session:
        if user_id is not None:
            await set_rls_user_context(session, user_id, is_admin)
        yield session

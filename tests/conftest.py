"""Pytest configuration and shared fixtures."""

from collections.abc import AsyncGenerator, Generator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database.models import Base


@pytest.fixture(autouse=True)
def reset_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Reset environment variables for each test."""
    # Clear any existing environment variables that might interfere
    env_vars_to_clear = [
        "ABS_URL",
        "BOOKWYRM_DOMAIN",
        "ENCRYPTION_KEY",
        "DATABASE_URL",
        "LOG_LEVEL",
        "PAUSE_DETECTION_MINUTES",
    ]

    for var in env_vars_to_clear:
        monkeypatch.delenv(var, raising=False)

    yield

    # Cleanup after test
    from src.config import reset_settings

    reset_settings()


@pytest.fixture
def valid_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set up valid environment variables for testing."""
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
    # Use a valid Fernet key for testing
    monkeypatch.setenv("ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE=")


@pytest.fixture
async def db_engine():
    """Create async engine for testing with in-memory SQLite."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )

    # Create tables with checkfirst=True to avoid duplicate index errors
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all, checkfirst=True)

    yield engine

    # Cleanup
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create async database session for testing."""
    async_session_maker = async_sessionmaker(
        db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session_maker() as session:
        yield session

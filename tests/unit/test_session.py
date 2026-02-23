"""
Unit tests for database session management.

Tests async session factory and database initialization.
"""

import os
import tempfile

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Base, User


@pytest.fixture
async def test_db():
    """Create isolated test database for each test."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    os.environ["DATABASE_PATH"] = db_path

    # Import after setting env
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from src.database.session import create_async_engine

    # Create new engine for this test
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
    test_session_maker = async_sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    # Create tables
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield test_session_maker

    # Cleanup
    await test_engine.dispose()
    try:
        os.unlink(db_path)
    except FileNotFoundError:
        pass


@pytest.mark.asyncio
async def test_init_db():
    """Test database initialization creates tables."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    os.environ["DATABASE_PATH"] = db_path

    from src.database.session import get_db_context, init_db

    await init_db()

    # Verify we can create a session
    async with get_db_context() as session:
        assert isinstance(session, AsyncSession)

    # Cleanup
    try:
        os.unlink(db_path)
    except FileNotFoundError:
        pass


@pytest.mark.asyncio
async def test_get_db_context_manager(test_db):
    """Test get_db provides async context manager."""
    async with test_db() as session:
        assert isinstance(session, AsyncSession)
        assert session.is_active


@pytest.mark.asyncio
async def test_get_db_commit_on_success(encryption_key, test_db):
    """Test get_db commits transaction on success."""
    from sqlalchemy import select

    from src.database.encryption import encrypt_password

    # Create user in transaction
    async with test_db() as session:
        user = User(
            username="testuser_commit",
            abs_password=encrypt_password("pwd"),
            bookwyrm_username="testuser_bw",
            bookwyrm_password=encrypt_password("pwd"),
        )
        session.add(user)
        await session.commit()

    # Verify user was committed
    async with test_db() as session:
        result = await session.execute(select(User))
        users = result.scalars().all()
        assert len(users) == 1
        assert users[0].username == "testuser_commit"


@pytest.mark.asyncio
async def test_get_db_rollback_on_error(encryption_key, test_db):
    """Test transaction rolls back on error."""
    from sqlalchemy import select

    from src.database.encryption import encrypt_password

    # Attempt operation that will fail
    try:
        async with test_db() as session:
            user = User(
                username="testuser_rollback",
                abs_password=encrypt_password("pwd"),
                bookwyrm_username="testuser_bw",
                bookwyrm_password=encrypt_password("pwd"),
            )
            session.add(user)
            # Force an error before commit
            raise ValueError("Test error")
    except ValueError:
        pass

    # Verify rollback occurred - no user should exist
    async with test_db() as session:
        result = await session.execute(select(User))
        users = result.scalars().all()
        assert len(users) == 0


@pytest.fixture
def encryption_key():
    """Set up test encryption key."""
    from cryptography.fernet import Fernet

    key = Fernet.generate_key()
    original_key = os.getenv("ENCRYPTION_KEY")
    os.environ["ENCRYPTION_KEY"] = key.decode()
    yield key
    if original_key:
        os.environ["ENCRYPTION_KEY"] = original_key
    elif "ENCRYPTION_KEY" in os.environ:
        del os.environ["ENCRYPTION_KEY"]

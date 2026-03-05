"""
Unit tests for database models.

Tests SQLAlchemy models with relationships and constraints.
"""

import os
from datetime import UTC, datetime

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, SyncLog, SyncState, User

# Test database URL
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def db_engine():
    """Create test database engine with isolated in-memory database."""
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine):
    """Create test database session."""
    async_session = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest.fixture
def encryption_key():
    """Set up test encryption key."""
    key = Fernet.generate_key()
    original_key = os.getenv("ENCRYPTION_KEY")
    os.environ["ENCRYPTION_KEY"] = key.decode()
    yield key
    if original_key:
        os.environ["ENCRYPTION_KEY"] = original_key
    elif "ENCRYPTION_KEY" in os.environ:
        del os.environ["ENCRYPTION_KEY"]


@pytest.mark.asyncio
async def test_create_user(db_session, encryption_key):
    """Test creating a user with encrypted credentials."""
    encrypted_abs_pwd = encrypt_password("abs_password")
    encrypted_bw_pwd = encrypt_password("bw_password")

    user = User(
        username="testuser",
        abs_password=encrypted_abs_pwd,
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypted_bw_pwd,
    )

    db_session.add(user)
    await db_session.commit()

    assert user.id is not None
    assert user.username == "testuser"
    assert user.is_active is True
    assert user.created_at is not None
    assert user.updated_at is not None


@pytest.mark.asyncio
async def test_user_repr(db_session, encryption_key):
    """Test User __repr__ method."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    repr_str = repr(user)
    assert "User" in repr_str
    assert "testuser" in repr_str
    assert str(user.id) in repr_str


@pytest.mark.asyncio
async def test_user_unique_username(db_session, encryption_key):
    """Test unique constraint on username."""
    user1 = User(
        username="duplicate",
        abs_password=encrypt_password("pwd1"),
        bookwyrm_username="bw1",
        bookwyrm_password=encrypt_password("pwd1"),
    )
    user2 = User(
        username="duplicate",
        abs_password=encrypt_password("pwd2"),
        bookwyrm_username="bw2",
        bookwyrm_password=encrypt_password("pwd2"),
    )

    db_session.add(user1)
    await db_session.commit()

    db_session.add(user2)
    with pytest.raises(IntegrityError):
        await db_session.commit()


@pytest.mark.asyncio
async def test_create_book_mapping(db_session, encryption_key):
    """Test creating a book mapping."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    mapping = BookMapping(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_456",
        confidence_score=0.95,
        is_manual=False,
    )
    db_session.add(mapping)
    await db_session.commit()

    assert mapping.id is not None
    assert mapping.user_id == user.id
    assert mapping.confidence_score == 0.95
    assert mapping.is_manual is False


@pytest.mark.asyncio
async def test_book_mapping_unique_constraint(db_session, encryption_key):
    """Test unique constraint on (user_id, abs_library_item_id)."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    mapping1 = BookMapping(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_456",
        confidence_score=0.95,
    )
    mapping2 = BookMapping(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_789",
        confidence_score=0.90,
    )

    db_session.add(mapping1)
    await db_session.commit()

    db_session.add(mapping2)
    with pytest.raises(IntegrityError):
        await db_session.commit()


@pytest.mark.asyncio
async def test_user_book_mapping_relationship(db_session, encryption_key):
    """Test relationship between User and BookMapping."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    mapping = BookMapping(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_456",
        confidence_score=0.95,
    )
    db_session.add(mapping)
    await db_session.commit()

    # Load user with relationships using eager loading
    result = await db_session.execute(
        select(User).options(selectinload(User.book_mappings)).where(User.id == user.id)
    )
    loaded_user = result.scalar_one()

    assert len(loaded_user.book_mappings) == 1
    assert loaded_user.book_mappings[0].id == mapping.id

    # Load mapping with user relationship
    result = await db_session.execute(
        select(BookMapping)
        .options(selectinload(BookMapping.user))
        .where(BookMapping.id == mapping.id)
    )
    loaded_mapping = result.scalar_one()

    assert loaded_mapping.user.username == "testuser"


@pytest.mark.asyncio
async def test_create_sync_state(db_session, encryption_key):
    """Test creating a sync state."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    sync_state = SyncState(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        last_sync_time=datetime.now(UTC),
        last_progress=0.5,
        sync_count=1,
    )
    db_session.add(sync_state)
    await db_session.commit()

    assert sync_state.id is not None
    assert sync_state.sync_count == 1
    assert sync_state.last_progress == 0.5


@pytest.mark.asyncio
async def test_create_sync_log(db_session, encryption_key):
    """Test creating a sync log."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    log = SyncLog(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_456",
        action="update_progress",
        progress=0.75,
        success=True,
    )
    db_session.add(log)
    await db_session.commit()

    assert log.id is not None
    assert log.success is True
    assert log.action == "update_progress"
    assert log.error_message is None


@pytest.mark.asyncio
async def test_cascade_delete_user(db_session, encryption_key):
    """Test CASCADE delete removes related records."""
    user = User(
        username="testuser",
        abs_password=encrypt_password("pwd"),
        bookwyrm_username="testuser_bw",
        bookwyrm_password=encrypt_password("pwd"),
    )
    db_session.add(user)
    await db_session.commit()

    mapping = BookMapping(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        bookwyrm_book_id="bw_book_456",
        confidence_score=0.95,
    )
    sync_state = SyncState(
        user_id=user.id, abs_library_item_id="abs_item_123", sync_count=1
    )
    log = SyncLog(
        user_id=user.id,
        abs_library_item_id="abs_item_123",
        action="test",
        success=True,
    )
    db_session.add_all([mapping, sync_state, log])
    await db_session.commit()

    # Delete user
    await db_session.delete(user)
    await db_session.commit()

    # Verify related records are deleted
    from sqlalchemy import select

    mappings = await db_session.execute(select(BookMapping))
    assert len(mappings.scalars().all()) == 0

    states = await db_session.execute(select(SyncState))
    assert len(states.scalars().all()) == 0

    logs = await db_session.execute(select(SyncLog))
    assert len(logs.scalars().all()) == 0

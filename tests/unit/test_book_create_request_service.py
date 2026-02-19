"""Unit tests for book create request service."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database.models import Base, BookCreateRequest, User
from src.services.book_create_requests import BookCreateRequestService


@pytest.fixture
async def db_session() -> AsyncSession:
    """Create isolated in-memory database session for service tests."""
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def db_user(db_session: AsyncSession) -> User:
    """Create a minimal user row for FK references."""
    user = User(
        username="service_test_user",
        abs_password=b"abs",
        bookwyrm_username="bw_user",
        bookwyrm_password=b"bw",
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.mark.asyncio
async def test_create_pending_request_returns_tokens(
    db_session: AsyncSession, db_user: User
) -> None:
    """Creating a new request returns approve/reject tokens."""
    service = BookCreateRequestService(db_session)

    result = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-1",
        payload_json={"title": "Dune", "author": "Frank Herbert"},
        risk_reason="No match",
        secret_key="service-secret",
        ttl_minutes=15,
    )
    await db_session.commit()

    assert result.request.id is not None
    assert result.request.status == BookCreateRequestService.PENDING
    assert result.approve_token != ""
    assert result.reject_token != ""
    assert result.request.token_hash is not None
    assert result.request.token_expires_at is not None


@pytest.mark.asyncio
async def test_create_pending_request_dedupes_active(
    db_session: AsyncSession, db_user: User
) -> None:
    """Active pending request dedupes and returns empty token pair."""
    service = BookCreateRequestService(db_session)

    first = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-2",
        payload_json={"title": "Book", "author": "A"},
        risk_reason=None,
        secret_key="service-secret",
        ttl_minutes=15,
    )
    await db_session.commit()

    second = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-2",
        payload_json={"title": "Book", "author": "A"},
        risk_reason=None,
        secret_key="service-secret",
        ttl_minutes=15,
    )

    assert second.request.id == first.request.id
    assert second.approve_token == ""
    assert second.reject_token == ""


@pytest.mark.asyncio
async def test_create_pending_request_reissues_for_expired(
    db_session: AsyncSession, db_user: User
) -> None:
    """Expired request is reused and issued fresh tokens."""
    service = BookCreateRequestService(db_session)

    original = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-3",
        payload_json={"title": "Old", "author": "Author"},
        risk_reason="Old",
        secret_key="service-secret",
        ttl_minutes=15,
    )
    original.request.token_expires_at = datetime.now(UTC).replace(
        tzinfo=None
    ) - timedelta(minutes=1)
    await db_session.commit()

    refreshed = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-3",
        payload_json={"title": "New", "author": "Author"},
        risk_reason="Retry",
        secret_key="service-secret",
        ttl_minutes=15,
    )

    assert refreshed.request.id == original.request.id
    assert refreshed.approve_token != ""
    assert refreshed.reject_token != ""
    assert refreshed.request.status == BookCreateRequestService.PENDING


@pytest.mark.asyncio
async def test_approve_request_is_one_time(
    db_session: AsyncSession, db_user: User
) -> None:
    """Approve token can only be used once."""
    service = BookCreateRequestService(db_session)
    created = await service.create_pending_request(
        user_id=db_user.id,
        abs_library_item_id="abs-item-4",
        payload_json={"title": "Approve", "author": "Author"},
        risk_reason=None,
        secret_key="service-secret",
        ttl_minutes=15,
    )
    await db_session.commit()

    ok_first = await service.approve_request(
        created.request,
        created.approve_token,
        "service-secret",
    )
    await db_session.commit()

    ok_second = await service.approve_request(
        created.request,
        created.approve_token,
        "service-secret",
    )

    assert ok_first is True
    assert ok_second is False
    assert created.request.status == BookCreateRequestService.APPROVED
    assert created.request.token_used_at is not None


@pytest.mark.asyncio
async def test_count_executed_since_counts_rows(
    db_session: AsyncSession, db_user: User
) -> None:
    """Executed count query returns only executed rows in interval."""
    now = datetime.utcnow()
    db_session.add(
        BookCreateRequest(
            user_id=db_user.id,
            abs_library_item_id="a",
            status=BookCreateRequestService.EXECUTED,
            idempotency_key="k1",
            executed_at=now,
        )
    )
    db_session.add(
        BookCreateRequest(
            user_id=db_user.id,
            abs_library_item_id="b",
            status=BookCreateRequestService.FAILED,
            idempotency_key="k2",
            executed_at=now,
        )
    )
    await db_session.commit()

    service = BookCreateRequestService(db_session)
    count = await service.count_executed_since(
        user_id=db_user.id,
        since=now - timedelta(minutes=10),
    )

    assert count == 1

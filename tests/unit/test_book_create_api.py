"""API tests for book create approval workflow."""

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.auth.dependencies import get_current_user
from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, User
from src.database.session import get_db


@pytest.fixture(autouse=True)
def setup_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set environment required by Settings for this module."""
    monkeypatch.setenv("ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite://")
    monkeypatch.setenv("ENABLE_BOOK_CREATE", "true")
    monkeypatch.setenv("BOOK_CREATE_APPROVAL_MODE", "ntfy")
    monkeypatch.setenv("BOOK_CREATE_APPROVAL_SECRET", "api-test-secret")
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://192.168.0.175:8000")
    monkeypatch.setenv("BOOK_CREATE_MAX_PER_DAY", "10")

    from src.config import reset_settings

    reset_settings()


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create isolated database session."""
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
async def test_user(db_session: AsyncSession) -> User:
    """Create user used for auth override."""
    user = User(
        username="api_test_user",
        abs_password=encrypt_password("ApiAbsPassword123!"),
        bookwyrm_username="api_bw_user",
        bookwyrm_password=encrypt_password("ApiBwPassword456!"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.fixture
def client(db_session: AsyncSession, test_user: User):
    """Create test client with dependency overrides."""
    from src.api.book_create import router as book_create_router

    app = FastAPI()
    app.include_router(book_create_router)

    async def override_get_db():
        yield db_session

    async def override_get_current_user() -> User:
        return test_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@patch("src.api.book_create.get_alerter")
def test_create_book_request_returns_links(
    mock_get_alerter: MagicMock,
    client: TestClient,
    test_user: User,
) -> None:
    """Create endpoint queues request and returns approval links."""
    mock_alerter = MagicMock()
    mock_alerter.send_alert = AsyncMock(return_value=True)
    mock_get_alerter.return_value = mock_alerter

    response = client.post(
        f"/api/users/{test_user.id}/book-create-requests",
        json={
            "abs_library_item_id": "abs-item-api-1",
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9780441013593",
        },
    )

    assert response.status_code == 202
    body = response.json()
    assert body["deduped"] is False
    assert "/api/book-create/approve/" in body["approve_url"]
    assert "/api/book-create/reject/" in body["reject_url"]


@patch("src.api.book_create.get_alerter")
@patch("src.api.book_create.BookWyrmClient.from_user")
async def test_approve_request_executes_and_creates_mapping(
    mock_from_user: MagicMock,
    mock_get_alerter: MagicMock,
    client: TestClient,
    test_user: User,
    db_session: AsyncSession,
) -> None:
    """Approving a pending request executes create-book and writes mapping."""
    mock_alerter = MagicMock()
    mock_alerter.send_alert = AsyncMock(return_value=True)
    mock_get_alerter.return_value = mock_alerter

    fake_client = MagicMock()
    fake_client.session.initialize = AsyncMock(return_value=None)
    fake_client.session.close = AsyncMock(return_value=None)
    fake_client.create_book_from_metadata = AsyncMock(return_value=777)
    fake_client.add_to_shelf = AsyncMock(return_value=None)
    mock_from_user.return_value = fake_client

    create_resp = client.post(
        f"/api/users/{test_user.id}/book-create-requests",
        json={
            "abs_library_item_id": "abs-item-api-2",
            "title": "Children of Dune",
            "author": "Frank Herbert",
        },
    )
    assert create_resp.status_code == 202
    created = create_resp.json()

    approve_url = created["approve_url"]
    parsed = urlparse(approve_url)
    token = parse_qs(parsed.query)["token"][0]

    approve_resp = client.post(
        parsed.path,
        params={"token": token},
    )

    assert approve_resp.status_code == 200
    approved = approve_resp.json()
    assert approved["new_status"] == "executed"
    assert approved["bookwyrm_book_id"] == "777"

    result = await db_session.execute(
        select(BookMapping).where(BookMapping.abs_library_item_id == "abs-item-api-2")
    )
    mapping = result.scalar_one_or_none()
    assert mapping is not None
    assert mapping.bookwyrm_book_id == "777"


@patch("src.api.book_create.get_alerter")
def test_reject_request_marks_rejected(
    mock_get_alerter: MagicMock,
    client: TestClient,
    test_user: User,
) -> None:
    """Reject endpoint marks request rejected without execution."""
    mock_alerter = MagicMock()
    mock_alerter.send_alert = AsyncMock(return_value=True)
    mock_get_alerter.return_value = mock_alerter

    create_resp = client.post(
        f"/api/users/{test_user.id}/book-create-requests",
        json={
            "abs_library_item_id": "abs-item-api-3",
            "title": "God Emperor of Dune",
            "author": "Frank Herbert",
        },
    )
    assert create_resp.status_code == 202
    created = create_resp.json()

    reject_url = created["reject_url"]
    parsed = urlparse(reject_url)
    token = parse_qs(parsed.query)["token"][0]

    reject_resp = client.post(parsed.path, params={"token": token})
    assert reject_resp.status_code == 200
    rejected = reject_resp.json()
    assert rejected["new_status"] == "rejected"
    assert rejected["bookwyrm_book_id"] is None

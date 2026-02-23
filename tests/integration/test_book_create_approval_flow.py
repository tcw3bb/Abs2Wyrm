"""Integration test for unmatched -> pending -> approved create-book flow."""

from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import get_current_user
from src.database.encryption import encrypt_password
from src.database.models import BookCreateRequest, BookMapping, User
from src.services.book_create_requests import BookCreateRequestService
from src.sync.mapping_manager import MappingManager


@pytest.mark.asyncio
@patch("src.api.book_create.BookWyrmClient.from_user")
@patch("src.api.book_create.get_alerter")
@patch("src.sync.mapping_manager.get_alerter")
async def test_unmatched_to_pending_to_approved_execution(
    mock_mapping_get_alerter: MagicMock,
    mock_api_get_alerter: MagicMock,
    mock_from_user: MagicMock,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unmatched book queues approval request and approval executes create-book."""
    monkeypatch.setenv("ENABLE_BOOK_CREATE", "true")
    monkeypatch.setenv("BOOK_CREATE_APPROVAL_MODE", "ntfy")
    monkeypatch.setenv("BOOK_CREATE_APPROVAL_SECRET", "integration-secret")
    monkeypatch.setenv("BOOK_CREATE_APPROVAL_TTL_MINUTES", "15")
    monkeypatch.setenv("BOOK_CREATE_MAX_PER_DAY", "10")
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://192.168.0.175:8000")

    from src.config import reset_settings

    reset_settings()

    user = User(
        username="integration_user",
        abs_password=encrypt_password("TestPass123!"),
        bookwyrm_username="integration_bw",
        bookwyrm_password=encrypt_password("BwPass123!"),
        is_active=True,
        auto_add_books=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    user_id = cast(int, user.id)

    mock_mapping_alerter = MagicMock()
    mock_mapping_alerter.send_alert = AsyncMock(return_value=True)
    mock_mapping_get_alerter.return_value = mock_mapping_alerter

    mock_api_alerter = MagicMock()
    mock_api_alerter.send_alert = AsyncMock(return_value=True)
    mock_api_get_alerter.return_value = mock_api_alerter

    fake_client = MagicMock()
    fake_client.session.initialize = AsyncMock(return_value=None)
    fake_client.session.close = AsyncMock(return_value=None)
    fake_client.create_book_from_metadata = AsyncMock(return_value=555)
    fake_client.add_to_shelf = AsyncMock(return_value=None)
    mock_from_user.return_value = fake_client

    matcher = MagicMock()
    matcher.match_book = AsyncMock(return_value=SimpleNamespace(success=False))

    mock_abs_client = MagicMock()
    mock_abs_client.get_library_item = AsyncMock(return_value=None)

    manager = MappingManager(
        bookwyrm_client=MagicMock(),
        book_matcher=matcher,
        audiobookshelf_client=mock_abs_client,
        db_session=db_session,
    )

    original_create_pending = BookCreateRequestService.create_pending_request
    captured_tokens: dict[str, str] = {}

    async def capture_create_pending(
        self: BookCreateRequestService,
        user_id: int,
        abs_library_item_id: str,
        payload_json: dict,
        risk_reason: str | None,
        secret_key: str,
        ttl_minutes: int = 15,
    ):
        result = await original_create_pending(
            self,
            user_id=user_id,
            abs_library_item_id=abs_library_item_id,
            payload_json=payload_json,
            risk_reason=risk_reason,
            secret_key=secret_key,
            ttl_minutes=ttl_minutes,
        )
        captured_tokens["approve_token"] = result.approve_token
        return result

    abs_book = {
        "id": "abs-book-42",
        "title": "The Test Book",
        "author": "Example Author",
        "isbn": "9780441013593",
    }

    with patch.object(
        BookCreateRequestService,
        "create_pending_request",
        new=capture_create_pending,
    ):
        mapping = await manager.get_or_create_mapping(user_id, abs_book)
    assert mapping is None

    request_result = await db_session.execute(
        select(BookCreateRequest).where(
            BookCreateRequest.user_id == user_id,
            BookCreateRequest.abs_library_item_id == "abs-book-42",
        )
    )
    request_obj = request_result.scalar_one_or_none()
    assert request_obj is not None
    request_obj = cast(BookCreateRequest, request_obj)
    assert cast(str, request_obj.status) == "pending"

    token = captured_tokens["approve_token"]

    from src.api.book_create import (
        _execute_approved_request,
        _get_api_db_session,
    )
    from src.api.book_create import router as book_create_router

    app = FastAPI()
    app.include_router(book_create_router)

    async def override_get_db():
        yield db_session

    async def override_get_current_user() -> User:
        return user

    app.dependency_overrides[_get_api_db_session] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    with TestClient(app) as client:
        response = client.post(
            f"/api/book-create/approve/{request_obj.id}",
            params={"token": token},
        )

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["new_status"] == "approved"
    assert body["bookwyrm_book_id"] is None

    await _execute_approved_request(cast(int, request_obj.id), session=db_session)

    mapping_row_result = await db_session.execute(
        select(BookMapping).where(
            BookMapping.user_id == user_id,
            BookMapping.abs_library_item_id == "abs-book-42",
        )
    )
    mapping_row = mapping_row_result.scalar_one_or_none()
    assert mapping_row is not None
    assert cast(str, mapping_row.bookwyrm_book_id) == "555"

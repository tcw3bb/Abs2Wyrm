"""Unit tests for mapping API endpoints."""

import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from src.database.session import get_db
from src.api.mappings import router as mappings_router
from src.database.models import BookMapping, User
from src.auth.dependencies import get_current_user
from src.auth.middleware import verify_api_key


def create_mock_mapping():
    """Create a mock book mapping."""
    mapping = MagicMock()
    mapping.id = 1
    mapping.user_id = 1
    mapping.abs_library_item_id = "li_test123"
    mapping.bookwyrm_book_id = "12345"
    mapping.confidence_score = 1.0
    mapping.is_manual = True
    mapping.created_at = datetime.now(timezone.utc)
    return mapping


def create_mock_user(user_id: int = 1):
    """Create a mock user."""
    user = MagicMock()
    user.id = user_id
    user.username = f"testuser{user_id}"
    user.is_active = True
    return user


@pytest.fixture
def app():
    """Create test FastAPI app."""
    app = FastAPI()
    app.include_router(mappings_router)

    async def override_verify_auth():
        return {"user_id": 1, "scopes": ["read", "write"], "api_key_id": 1}

    async def override_get_current_user(session: AsyncSession = None, auth: dict = None):
        return create_mock_user(auth.get("user_id", 1))

    app.dependency_overrides[verify_api_key] = override_verify_auth
    app.dependency_overrides[get_current_user] = override_get_current_user
    return app


@pytest.mark.asyncio
async def test_list_mappings_success(app):
    """Test listing mappings for a user."""
    mock_user = create_mock_user(1)
    mock_mapping = create_mock_mapping()

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)

        mock_session.get = AsyncMock(return_value=mock_user)

        result = MagicMock()
        result.scalars().all.return_value = [mock_mapping]

        count_result = MagicMock()
        count_result.scalar_one.return_value = 1

        call_count = [0]
        async def execute(stmt):
            call_count[0] += 1
            return result if call_count[0] == 1 else count_result

        mock_session.execute = execute
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/users/1/mappings", headers={"X-API-Key": "test-api-key"})

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["mappings"]) == 1


@pytest.mark.asyncio
async def test_list_mappings_user_not_found(app):
    """Test listing mappings for non-existent user."""

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)
        mock_session.get = AsyncMock(return_value=None)

        result = MagicMock()
        result.scalar_one.return_value = 0
        mock_session.execute = AsyncMock(return_value=result)

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/users/999/mappings", headers={"X-API-Key": "test-api-key"})

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_mapping_success(app):
    """Test creating a new mapping."""
    mock_user = create_mock_user(1)
    new_mapping = create_mock_mapping()

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)
        mock_session.get = AsyncMock(return_value=mock_user)

        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result)
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        
        # Simulate refresh setting the ID and created_at
        async def refresh(obj):
            obj.id = 1
            obj.created_at = datetime.now(timezone.utc)
        
        mock_session.refresh = refresh

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/users/1/mappings",
            headers={"X-API-Key": "test-api-key"},
            json={
                "abs_library_item_id": "li_test123",
                "bookwyrm_book_id": "12345",
                "confidence_score": 1.0,
                "is_manual": True
            }
        )

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_mapping_duplicate(app):
    """Test creating duplicate mapping fails."""
    mock_user = create_mock_user(1)
    mock_mapping = create_mock_mapping()

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)
        mock_session.get = AsyncMock(return_value=mock_user)

        result = MagicMock()
        result.scalar_one_or_none.return_value = mock_mapping
        mock_session.execute = AsyncMock(return_value=result)

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/users/1/mappings",
            headers={"X-API-Key": "test-api-key"},
            json={
                "abs_library_item_id": "li_test123",
                "bookwyrm_book_id": "12345"
            }
        )

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_mapping_success(app):
    """Test updating an existing mapping."""
    mock_mapping = create_mock_mapping()

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)

        result = MagicMock()
        result.scalar_one_or_none.return_value = mock_mapping
        mock_session.execute = AsyncMock(return_value=result)
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock()

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.patch(
            "/api/users/1/mappings/1",
            headers={"X-API-Key": "test-api-key"},
            json={"bookwyrm_book_id": "67890"}
        )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_update_mapping_not_found(app):
    """Test updating non-existent mapping."""

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)

        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result)

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.patch(
            "/api/users/1/mappings/999",
            headers={"X-API-Key": "test-api-key"},
            json={"bookwyrm_book_id": "67890"}
        )

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_mapping_success(app):
    """Test deleting a mapping."""
    mock_mapping = create_mock_mapping()

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)

        result = MagicMock()
        result.scalar_one_or_none.return_value = mock_mapping
        mock_session.execute = AsyncMock(return_value=result)
        mock_session.delete = AsyncMock()
        mock_session.commit = AsyncMock()

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.delete("/api/users/1/mappings/1", headers={"X-API-Key": "test-api-key"})

    assert response.status_code == 204


@pytest.mark.asyncio
async def test_delete_mapping_not_found(app):
    """Test deleting non-existent mapping."""

    async def override_get_db():
        mock_session = AsyncMock(spec=AsyncSession)

        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        mock_session.execute = AsyncMock(return_value=result)

        yield mock_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.delete("/api/users/1/mappings/999", headers={"X-API-Key": "test-api-key"})

    assert response.status_code == 404

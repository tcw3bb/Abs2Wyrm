"""Unit tests for mapping API endpoints."""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, User
from src.database.session import get_db

TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


# Set up environment for this module's tests
@pytest.fixture(autouse=True)
async def setup_test_env(monkeypatch):
    """Set up test environment variables for all tests in this module."""
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    # Use isolated in-memory database (empty string = new database per connection)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite://")
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")

    # CRITICAL: Reset the global database engine before each test
    # This ensures each test gets a fresh database without index conflicts
    import src.database.session as db_session

    if hasattr(db_session, "engine") and db_session.engine is not None:
        await db_session.engine.dispose()

    # Recreate the engine with a fresh in-memory database
    from sqlalchemy.ext.asyncio import create_async_engine

    db_session.engine = create_async_engine("sqlite+aiosqlite://", echo=False)

    yield

    # Cleanup after test
    if hasattr(db_session, "engine") and db_session.engine is not None:
        await db_session.engine.dispose()


def get_test_app():
    """Create a fresh app instance for testing to avoid import-time initialization issues."""
    from src.app_factory import create_app

    # Create app without triggering startup handlers
    app = create_app()

    # Clear lifespan context manager to prevent startup/shutdown handlers from running
    app.router.lifespan_context = None

    return app


@pytest.fixture
async def test_engine():
    """Create test database engine with isolated in-memory database."""
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)

    # Create tables, ignoring "already exists" errors for indexes
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        # Ignore index/table already exists errors (happens due to SQLAlchemy metadata caching)
        if "already exists" not in str(e).lower():
            raise

    yield engine
    await engine.dispose()


@pytest.fixture
async def test_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session() as session:
        yield session


@pytest.fixture
def mock_user():
    """Create a mock user object for authentication tests (not persisted to database)."""
    # Create a mock user object that's NOT added to the database
    # This is only used for dependency overrides, not as a real DB record
    user = User(
        id=1,
        username="test_admin",
        abs_password=encrypt_password("TestPassword123!"),
        bookwyrm_username="test_admin_bw",
        bookwyrm_password=encrypt_password("BwTestPassword456!"),
        is_active=True,
    )
    return user


@pytest.fixture
def client(test_session, mock_user):
    """Create test client with database override."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a fresh app instance for testing
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        """Mock API key verification for testing."""
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        """Return the real mock user from the database."""
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


def create_mock_mapping():
    """Create a mock book mapping."""
    mapping = MagicMock()
    mapping.id = 1
    mapping.user_id = 1
    mapping.abs_library_item_id = "li_test123"
    mapping.bookwyrm_book_id = "12345"
    mapping.confidence_score = 1.0
    mapping.is_manual = True
    mapping.created_at = datetime.now(UTC)
    return mapping


@pytest.mark.asyncio
async def test_list_mappings_success(test_session, mock_user):
    """Test listing mappings for a user."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a test user in the database
    test_session.add(mock_user)
    await test_session.commit()
    await test_session.refresh(mock_user)

    # Create a test mapping
    mapping = BookMapping(
        user_id=mock_user.id,
        abs_library_item_id="li_test123",
        bookwyrm_book_id="12345",
        confidence_score=1.0,
        is_manual=True,
    )
    test_session.add(mapping)
    await test_session.commit()

    # Set up test client
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    # Test list mappings
    response = client.get("/api/users/1/mappings")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert len(data["mappings"]) == 1


def test_list_mappings_user_not_found(client):
    """Test listing mappings for non-existent user."""
    response = client.get("/api/users/999/mappings")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_mapping_success(test_session, mock_user):
    """Test creating a new mapping."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a test user in the database
    test_session.add(mock_user)
    await test_session.commit()
    await test_session.refresh(mock_user)

    # Set up test client
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    # Test create mapping
    response = client.post(
        "/api/users/1/mappings",
        json={
            "abs_library_item_id": "li_test123",
            "bookwyrm_book_id": "12345",
            "confidence_score": 1.0,
            "is_manual": True,
        },
    )

    app.dependency_overrides.clear()

    assert response.status_code == 201


@pytest.mark.asyncio
async def test_create_mapping_duplicate(test_session, mock_user):
    """Test creating duplicate mapping fails."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a test user in the database
    test_session.add(mock_user)
    await test_session.commit()
    await test_session.refresh(mock_user)

    # Create an existing mapping
    existing_mapping = BookMapping(
        user_id=mock_user.id,
        abs_library_item_id="li_test123",
        bookwyrm_book_id="12345",
        confidence_score=1.0,
        is_manual=True,
    )
    test_session.add(existing_mapping)
    await test_session.commit()

    # Set up test client
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    # Try to create duplicate
    response = client.post(
        "/api/users/1/mappings",
        json={"abs_library_item_id": "li_test123", "bookwyrm_book_id": "12345"},
    )

    app.dependency_overrides.clear()

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"]


@pytest.mark.asyncio
async def test_update_mapping_success(test_session, mock_user):
    """Test updating an existing mapping."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a test user in the database
    test_session.add(mock_user)
    await test_session.commit()
    await test_session.refresh(mock_user)

    # Create a test mapping
    mapping = BookMapping(
        user_id=mock_user.id,
        abs_library_item_id="li_test123",
        bookwyrm_book_id="12345",
        confidence_score=1.0,
        is_manual=True,
    )
    test_session.add(mapping)
    await test_session.commit()
    await test_session.refresh(mapping)

    # Set up test client
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    # Test update mapping
    response = client.patch(
        f"/api/users/{mock_user.id}/mappings/{mapping.id}",
        json={"bookwyrm_book_id": "67890"},
    )

    app.dependency_overrides.clear()

    assert response.status_code == 200


def test_update_mapping_not_found(client):
    """Test updating non-existent mapping."""
    response = client.patch(
        "/api/users/1/mappings/999",
        json={"bookwyrm_book_id": "67890"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_delete_mapping_success(test_session, mock_user):
    """Test deleting a mapping."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    # Create a test user in the database
    test_session.add(mock_user)
    await test_session.commit()
    await test_session.refresh(mock_user)

    # Create a test mapping
    mapping = BookMapping(
        user_id=mock_user.id,
        abs_library_item_id="li_test123",
        bookwyrm_book_id="12345",
        confidence_score=1.0,
        is_manual=True,
    )
    test_session.add(mapping)
    await test_session.commit()
    await test_session.refresh(mapping)

    # Set up test client
    app = get_test_app()

    async def override_get_db():
        yield test_session

    async def override_verify_api_key():
        return {"user_id": mock_user.id, "scopes": ["admin"], "api_key_id": 1}

    async def override_get_current_user():
        return mock_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[verify_api_key] = override_verify_api_key
    app.dependency_overrides[get_current_user] = override_get_current_user

    client = TestClient(app)

    # Test delete mapping
    response = client.delete(f"/api/users/{mock_user.id}/mappings/{mapping.id}")

    app.dependency_overrides.clear()

    assert response.status_code == 204


def test_delete_mapping_not_found(client):
    """Test deleting non-existent mapping."""
    response = client.delete("/api/users/1/mappings/999")
    assert response.status_code == 404

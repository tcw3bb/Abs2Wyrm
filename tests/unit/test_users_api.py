"""
Unit tests for user management API endpoints.

Tests CRUD operations with comprehensive coverage of success cases,
validation errors, and edge cases.
"""

from collections.abc import AsyncGenerator

import pytest

# Test database setup
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.database.encryption import decrypt_password
from src.database.models import Base, BookMapping, SyncState, User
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
    from src.database.encryption import encrypt_password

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


# --- CREATE USER TESTS ---


def test_create_user_success(client):
    """Test successful user creation."""
    response = client.post(
        "/api/users",
        json={
            "username": "test_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_test_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    assert response.status_code == 201
    data = response.json()

    assert data["id"] == 1
    assert data["username"] == "test_user"
    assert data["bookwyrm_username"] == "bw_test_user"
    assert data["is_active"] is True
    assert "abs_password" not in data  # Password should not be in response
    assert "bookwyrm_password" not in data
    assert "created_at" in data
    assert "updated_at" in data


def test_create_user_duplicate_username(client):
    """Test creating user with duplicate username."""
    # Create first user
    client.post(
        "/api/users",
        json={
            "username": "duplicate_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    # Try to create duplicate
    response = client.post(
        "/api/users",
        json={
            "username": "duplicate_user",
            "abs_password": "DifferentPass123!",
            "bookwyrm_username": "bw_different",
            "bookwyrm_password": "BwPassword789!",
        },
    )

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"].lower()


def test_create_user_validation_short_password(client):
    """Test validation error for password too short."""
    response = client.post(
        "/api/users",
        json={
            "username": "test_user",
            "abs_password": "short",  # Less than 8 characters
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    assert response.status_code == 422
    errors = response.json()
    assert "details" in errors  # Note: plural 'details' from validation handler


def test_create_user_validation_empty_username(client):
    """Test validation error for empty username."""
    response = client.post(
        "/api/users",
        json={
            "username": "",  # Empty string
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    assert response.status_code == 422


def test_create_user_validation_missing_fields(client):
    """Test validation error for missing required fields."""
    response = client.post(
        "/api/users",
        json={
            "username": "test_user",
            # Missing passwords and bookwyrm_username
        },
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_create_user_passwords_encrypted(test_session):
    """Test that passwords are encrypted in database."""
    # Create user via API (using sync test client in async test)
    app = get_test_app()
    app = get_test_app()
    client_instance = TestClient(app)

    async def override_get_db():
        yield test_session

    app.dependency_overrides[get_db] = override_get_db

    response = client_instance.post(
        "/api/users",
        json={
            "username": "encryption_test",
            "abs_password": "PlainPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPlainPassword123!",
        },
    )

    app.dependency_overrides.clear()
    assert response.status_code == 201

    # Verify passwords are encrypted in database
    result = await test_session.execute(
        select(User).where(User.username == "encryption_test")
    )
    user = result.scalar_one()

    # Passwords should be encrypted (bytes)
    assert isinstance(user.abs_password, bytes)
    assert isinstance(user.bookwyrm_password, bytes)

    # Should be able to decrypt
    decrypted_abs = decrypt_password(user.abs_password)
    decrypted_bw = decrypt_password(user.bookwyrm_password)

    assert decrypted_abs == "PlainPass123!"
    assert decrypted_bw == "BwPlainPassword123!"


# --- LIST USERS TESTS ---


def test_list_users_empty(client):
    """Test listing users when database is empty."""
    response = client.get("/api/users")

    assert response.status_code == 200
    assert response.json() == []


def test_list_users_single(client):
    """Test listing users with single user."""
    # Create user
    client.post(
        "/api/users",
        json={
            "username": "single_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    # List users
    response = client.get("/api/users")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["username"] == "single_user"
    assert "abs_password" not in data[0]
    assert "bookwyrm_password" not in data[0]


def test_list_users_multiple(client):
    """Test listing multiple users."""
    # Create multiple users
    for i in range(3):
        client.post(
            "/api/users",
            json={
                "username": f"user_{i}",
                "abs_password": "TestPass123!",
                "bookwyrm_username": f"bw_user_{i}",
                "bookwyrm_password": "BwPassword456!",
            },
        )

    # List users
    response = client.get("/api/users")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3

    # Verify all users present (no passwords)
    usernames = [user["username"] for user in data]
    assert "user_0" in usernames
    assert "user_1" in usernames
    assert "user_2" in usernames

    # Verify no passwords in any response
    for user in data:
        assert "abs_password" not in user
        assert "bookwyrm_password" not in user


# --- GET USER TESTS ---


def test_get_user_success(client):
    """Test getting a single user by ID."""
    # Create user
    create_response = client.post(
        "/api/users",
        json={
            "username": "get_test_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Get user
    response = client.get(f"/api/users/{user_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["id"] == user_id
    assert data["username"] == "get_test_user"
    assert data["bookwyrm_username"] == "bw_user"
    assert "abs_password" not in data
    assert "bookwyrm_password" not in data


def test_get_user_not_found(client):
    """Test getting non-existent user returns 404."""
    response = client.get("/api/users/999")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


# --- UPDATE USER TESTS ---


def test_update_user_partial_username(client):
    """Test partial update - only username."""
    # Create user
    create_response = client.post(
        "/api/users",
        json={
            "username": "original_username",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Update only username
    response = client.put(
        f"/api/users/{user_id}",
        json={"username": "updated_username"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "updated_username"
    assert data["bookwyrm_username"] == "bw_user"  # Unchanged


def test_update_user_full_update(client):
    """Test full update of all fields."""
    # Create user
    create_response = client.post(
        "/api/users",
        json={
            "username": "original_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "original_bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Full update
    response = client.put(
        f"/api/users/{user_id}",
        json={
            "username": "new_username",
            "abs_password": "NewPassword123!",
            "bookwyrm_username": "new_bw_username",
            "bookwyrm_password": "NewBwPassword456!",
            "is_active": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "new_username"
    assert data["bookwyrm_username"] == "new_bw_username"
    assert data["is_active"] is False
    assert "abs_password" not in data
    assert "bookwyrm_password" not in data


@pytest.mark.asyncio
async def test_update_user_password_reencrypted(test_session, mock_user):
    """Test that updated passwords are re-encrypted."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key
    from src.database.encryption import decrypt_password

    app = get_test_app()
    client_instance = TestClient(app)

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

    # Create user
    create_response = client_instance.post(
        "/api/users",
        json={
            "username": "password_update_test",
            "abs_password": "OrigPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "OrigBwPassword123!",
        },
    )
    user_id = create_response.json()["id"]

    # Update password
    update_response = client_instance.put(
        f"/api/users/{user_id}",
        json={"abs_password": "UpdatePass123!"},
    )
    assert update_response.status_code == 200

    app.dependency_overrides.clear()

    # Verify new password is encrypted correctly
    user = await test_session.get(User, user_id)
    decrypted = decrypt_password(user.abs_password)
    assert decrypted == "UpdatePass123!"


def test_update_user_not_found(client):
    """Test updating non-existent user returns 404."""
    response = client.put(
        "/api/users/999",
        json={"username": "new_username"},
    )

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_update_user_duplicate_username(client):
    """Test updating to duplicate username fails."""
    # Create two users
    client.post(
        "/api/users",
        json={
            "username": "user_1",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user_1",
            "bookwyrm_password": "BwPassword456!",
        },
    )

    create_response = client.post(
        "/api/users",
        json={
            "username": "user_2",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user_2",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_2_id = create_response.json()["id"]

    # Try to update user_2 to have user_1's username
    response = client.put(
        f"/api/users/{user_2_id}",
        json={"username": "user_1"},
    )

    assert response.status_code == 400
    assert "already exists" in response.json()["detail"].lower()


def test_update_user_no_changes(client):
    """Test update with no actual changes."""
    # Create user
    create_response = client.post(
        "/api/users",
        json={
            "username": "unchanged_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Update with empty request (no fields)
    response = client.put(
        f"/api/users/{user_id}",
        json={},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "unchanged_user"


# --- DELETE USER TESTS ---


def test_delete_user_success(client):
    """Test successful user deletion."""
    # Create user
    create_response = client.post(
        "/api/users",
        json={
            "username": "delete_test_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Delete user
    response = client.delete(f"/api/users/{user_id}")

    assert response.status_code == 204
    assert response.content == b""

    # Verify user is gone
    get_response = client.get(f"/api/users/{user_id}")
    assert get_response.status_code == 404


def test_delete_user_not_found(client):
    """Test deleting non-existent user returns 404."""
    response = client.delete("/api/users/999")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_delete_user_cascade_book_mappings(test_session, mock_user):
    """Test that deleting user cascades to book_mappings."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    app = get_test_app()
    client_instance = TestClient(app)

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

    # Create user
    create_response = client_instance.post(
        "/api/users",
        json={
            "username": "cascade_test_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Create book mapping
    book_mapping = BookMapping(
        user_id=user_id,
        abs_library_item_id="abs_book_123",
        bookwyrm_book_id="bw_book_456",
        confidence_score=0.95,
        is_manual=False,
    )
    test_session.add(book_mapping)
    await test_session.commit()

    # Verify mapping exists
    result = await test_session.execute(
        select(BookMapping).where(BookMapping.user_id == user_id)
    )
    assert result.scalar_one_or_none() is not None

    # Delete user
    delete_response = client_instance.delete(f"/api/users/{user_id}")
    assert delete_response.status_code == 204

    app.dependency_overrides.clear()

    # Verify mapping is deleted (cascade)
    result = await test_session.execute(
        select(BookMapping).where(BookMapping.user_id == user_id)
    )
    assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_delete_user_cascade_sync_states(test_session, mock_user):
    """Test that deleting user cascades to sync_states."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

    app = get_test_app()
    client_instance = TestClient(app)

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

    # Create user
    create_response = client_instance.post(
        "/api/users",
        json={
            "username": "cascade_sync_test",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_user",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    user_id = create_response.json()["id"]

    # Create sync state
    sync_state = SyncState(
        user_id=user_id,
        abs_library_item_id="abs_book_789",
        last_progress=0.5,
        sync_count=3,
    )
    test_session.add(sync_state)
    await test_session.commit()

    # Verify sync state exists
    result = await test_session.execute(
        select(SyncState).where(SyncState.user_id == user_id)
    )
    assert result.scalar_one_or_none() is not None

    # Delete user
    delete_response = client_instance.delete(f"/api/users/{user_id}")
    assert delete_response.status_code == 204

    app.dependency_overrides.clear()

    # Verify sync state is deleted (cascade)
    result = await test_session.execute(
        select(SyncState).where(SyncState.user_id == user_id)
    )
    assert result.scalar_one_or_none() is None


# --- INTEGRATION TESTS ---


def test_full_user_lifecycle(client):
    """Test complete user lifecycle: create, read, update, delete."""
    # Create
    create_response = client.post(
        "/api/users",
        json={
            "username": "lifecycle_user",
            "abs_password": "TestPass123!",
            "bookwyrm_username": "bw_lifecycle",
            "bookwyrm_password": "BwPassword456!",
        },
    )
    assert create_response.status_code == 201
    user_id = create_response.json()["id"]

    # Read (single)
    get_response = client.get(f"/api/users/{user_id}")
    assert get_response.status_code == 200
    assert get_response.json()["username"] == "lifecycle_user"

    # Read (list)
    list_response = client.get("/api/users")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    # Update
    update_response = client.put(
        f"/api/users/{user_id}",
        json={"username": "updated_lifecycle_user"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["username"] == "updated_lifecycle_user"

    # Delete
    delete_response = client.delete(f"/api/users/{user_id}")
    assert delete_response.status_code == 204

    # Verify deleted
    get_after_delete = client.get(f"/api/users/{user_id}")
    assert get_after_delete.status_code == 404


def test_multiple_users_independent(client):
    """Test that multiple users are independent."""
    # Create three users
    user_ids = []
    for i in range(3):
        response = client.post(
            "/api/users",
            json={
                "username": f"independent_user_{i}",
                "abs_password": "TestPass123!",
                "bookwyrm_username": f"bw_user_{i}",
                "bookwyrm_password": "BwPassword456!",
            },
        )
        user_ids.append(response.json()["id"])

    # Update one user
    client.put(
        f"/api/users/{user_ids[1]}",
        json={"username": "modified_user"},
    )

    # Verify other users unchanged
    user_0 = client.get(f"/api/users/{user_ids[0]}").json()
    user_2 = client.get(f"/api/users/{user_ids[2]}").json()

    assert user_0["username"] == "independent_user_0"
    assert user_2["username"] == "independent_user_2"

    # Delete one user
    client.delete(f"/api/users/{user_ids[0]}")

    # Verify others still exist
    assert client.get(f"/api/users/{user_ids[1]}").status_code == 200
    assert client.get(f"/api/users/{user_ids[2]}").status_code == 200

    # Verify deleted user is gone
    assert client.get(f"/api/users/{user_ids[0]}").status_code == 404

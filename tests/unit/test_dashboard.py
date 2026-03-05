"""
Unit tests for dashboard API endpoints.

Tests dashboard endpoints for stats, recent syncs, errors, and user activities.
"""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.api.dashboard_queries import (
    build_recent_syncs_where_clause,
    recent_syncs_total_query,
)
from src.api.dashboard_serializers import serialize_dashboard_stats
from src.database.models import (
    Base,
    BookMapping,
    FailedSync,
    SyncLog,
    User,
)
from src.database.session import get_db

TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
async def setup_test_env(monkeypatch):
    """Set up test environment variables for all tests in this module."""
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite://")
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")

    import src.database.session as db_session

    if hasattr(db_session, "engine") and db_session.engine is not None:
        await db_session.engine.dispose()

    db_session.engine = create_async_engine("sqlite+aiosqlite://", echo=False)

    yield

    if hasattr(db_session, "engine") and db_session.engine is not None:
        await db_session.engine.dispose()


def get_test_app():
    """Create a fresh app instance for testing to avoid import-time initialization issues."""
    from contextlib import asynccontextmanager

    from src.app_factory import create_app

    @asynccontextmanager
    async def mock_lifespan(app):
        yield

    app = create_app()
    app.router.lifespan_context = mock_lifespan

    return app


@pytest.fixture
async def test_engine():
    """Create test database engine with isolated in-memory database."""
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)

    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        if "already exists" not in str(e).lower():
            raise

    yield engine

    await engine.dispose()


@pytest.fixture
async def test_session(test_engine):
    """Create test database session."""
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session() as session:
        yield session


@pytest.fixture
def mock_user():
    """Create a mock user for authentication tests."""
    user = User(
        id=1,
        username="test_admin",
        abs_password=b"encrypted",
        bookwyrm_username="test_admin_bw",
        bookwyrm_password=b"encrypted",
        is_active=True,
    )
    return user


@pytest.fixture
def client(test_session, mock_user):
    """Create test client with database and auth overrides."""
    from src.auth.dependencies import get_current_user
    from src.auth.middleware import verify_api_key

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

    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
async def sample_data(test_session):
    """Create sample data for testing."""
    user1 = User(
        id=1,
        username="john",
        bookwyrm_username="john_bw",
        bookwyrm_password=b"encrypted",
        is_active=True,
    )
    user2 = User(
        id=2,
        username="jane",
        bookwyrm_username="jane_bw",
        bookwyrm_password=b"encrypted",
        is_active=True,
    )
    user3 = User(
        id=3,
        username="inactive_user",
        bookwyrm_username="inactive_bw",
        bookwyrm_password=b"encrypted",
        is_active=False,
    )

    test_session.add_all([user1, user2, user3])
    await test_session.commit()

    mapping1 = BookMapping(
        id=1,
        user_id=1,
        abs_library_item_id="abs_1",
        bookwyrm_book_id="1234",
        confidence_score=0.95,
        is_manual=False,
    )
    mapping2 = BookMapping(
        id=2,
        user_id=1,
        abs_library_item_id="abs_2",
        bookwyrm_book_id="5678",
        confidence_score=0.85,
        is_manual=True,
    )
    mapping3 = BookMapping(
        id=3,
        user_id=2,
        abs_library_item_id="abs_3",
        bookwyrm_book_id="9999",
        confidence_score=0.92,
        is_manual=False,
    )

    test_session.add_all([mapping1, mapping2, mapping3])
    await test_session.commit()

    now = datetime.now(UTC)
    for i in range(25):
        sync_log = SyncLog(
            user_id=1 if i % 2 == 0 else 2,
            abs_library_item_id=f"abs_{i}",
            bookwyrm_book_id=str(1000 + i),
            action="progress_update",
            progress=50.0 + i,
            success=i < 20,
            created_at=now - timedelta(minutes=i),
        )
        test_session.add(sync_log)

    failed_sync1 = FailedSync(
        user_id=1,
        abs_library_item_id="abs_failed_1",
        error_type="ConnectionError",
        error_message="Connection timeout",
        retry_count=3,
        last_attempt=now - timedelta(hours=1),
        resolved=False,
    )
    failed_sync2 = FailedSync(
        user_id=1,
        abs_library_item_id="abs_failed_2",
        error_type="ConnectionError",
        error_message="Connection refused",
        retry_count=2,
        last_attempt=now - timedelta(hours=2),
        resolved=False,
    )
    failed_sync3 = FailedSync(
        user_id=2,
        abs_library_item_id="abs_failed_3",
        error_type="AuthenticationError",
        error_message="Invalid credentials",
        retry_count=1,
        last_attempt=now - timedelta(hours=3),
        resolved=True,
        resolved_at=now - timedelta(hours=2),
    )

    test_session.add_all([failed_sync1, failed_sync2, failed_sync3])
    await test_session.commit()

    return {
        "users": [user1, user2, user3],
        "mappings": [mapping1, mapping2, mapping3],
    }


class TestDashboardStats:
    """Tests for GET /api/dashboard/stats endpoint."""

    def test_stats_requires_auth(self):
        """Test that stats endpoint requires authentication."""
        app = get_test_app()
        with TestClient(app) as client:
            response = client.get("/api/dashboard/stats")
            assert response.status_code in [401, 403, 422]

    def test_stats_empty_database(self, client):
        """Test stats returns zeros for empty database."""
        response = client.get("/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        assert data["total_users"] == 0
        assert data["active_users"] == 0
        assert data["total_book_mappings"] == 0
        assert data["total_syncs"] == 0

    def test_stats_with_data(self, client, sample_data):
        """Test stats returns correct counts with data."""
        response = client.get("/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()

        assert data["total_users"] == 3
        assert data["active_users"] == 2
        assert data["total_book_mappings"] == 3
        assert data["manual_mapped"] == 1
        assert data["auto_mapped"] == 2
        assert data["total_syncs"] == 25
        assert data["successful_syncs"] == 20
        assert data["failed_syncs"] == 5

    def test_stats_success_rate_calculation(self, client, sample_data):
        """Test success rate is calculated correctly."""
        response = client.get("/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()

        expected_rate = (20 / 25) * 100
        assert data["sync_success_rate"] == expected_rate


class TestRecentSyncs:
    """Tests for GET /api/dashboard/recent-syncs endpoint."""

    def test_recent_syncs_requires_auth(self):
        """Test that recent syncs endpoint requires authentication."""
        app = get_test_app()
        with TestClient(app) as client:
            response = client.get("/api/dashboard/recent-syncs")
            assert response.status_code in [401, 403, 422]

    def test_recent_syncs_empty(self, client):
        """Test recent syncs returns empty list for empty database."""
        response = client.get("/api/dashboard/recent-syncs")
        assert response.status_code == 200
        data = response.json()
        assert data["syncs"] == []
        assert data["total"] == 0

    def test_recent_syncs_pagination(self, client, sample_data):
        """Test pagination works correctly."""
        response = client.get("/api/dashboard/recent-syncs?limit=5&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["syncs"]) == 5
        assert data["total"] == 25
        assert data["limit"] == 5
        assert data["offset"] == 0

    def test_recent_syncs_filter_by_user(self, client, sample_data):
        """Test user filter works correctly."""
        response = client.get("/api/dashboard/recent-syncs?user_id=1")
        assert response.status_code == 200
        data = response.json()
        assert all(sync["user_id"] == 1 for sync in data["syncs"])

    def test_recent_syncs_filter_by_success(self, client, sample_data):
        """Test success filter works correctly."""
        response = client.get("/api/dashboard/recent-syncs?success=true")
        assert response.status_code == 200
        data = response.json()
        assert all(sync["success"] is True for sync in data["syncs"])

    def test_recent_syncs_order(self, client, sample_data):
        """Test results are ordered by most recent first."""
        response = client.get("/api/dashboard/recent-syncs?limit=3")
        assert response.status_code == 200
        data = response.json()
        syncs = data["syncs"]
        assert len(syncs) == 3
        times = [sync["created_at"] for sync in syncs]
        assert times == sorted(times, reverse=True)


class TestErrors:
    """Tests for GET /api/dashboard/errors endpoint."""

    def test_errors_requires_auth(self):
        """Test that errors endpoint requires authentication."""
        app = get_test_app()
        with TestClient(app) as client:
            response = client.get("/api/dashboard/errors")
            assert response.status_code in [401, 403, 422]

    def test_errors_empty(self, client):
        """Test errors returns empty list for empty database."""
        response = client.get("/api/dashboard/errors")
        assert response.status_code == 200
        data = response.json()
        assert data["errors"] == []
        assert data["unresolved_count"] == 0

    def test_errors_unresolved_count(self, client, sample_data):
        """Test unresolved count is accurate."""
        response = client.get("/api/dashboard/errors")
        assert response.status_code == 200
        data = response.json()
        assert data["unresolved_count"] == 2

    def test_errors_filter_resolved(self, client, sample_data):
        """Test resolved filter works."""
        response = client.get("/api/dashboard/errors?resolved=false")
        assert response.status_code == 200
        data = response.json()
        assert all(not error["resolved"] for error in data["errors"])

    def test_errors_type_aggregation(self, client, sample_data):
        """Test error types are grouped correctly."""
        response = client.get("/api/dashboard/errors")
        assert response.status_code == 200
        data = response.json()

        error_types = {et["error_type"]: et["count"] for et in data["error_types"]}
        assert error_types["ConnectionError"] == 2


class TestUserActivities:
    """Tests for GET /api/dashboard/users endpoint."""

    def test_users_requires_auth(self):
        """Test that users endpoint requires authentication."""
        app = get_test_app()
        with TestClient(app) as client:
            response = client.get("/api/dashboard/users")
            assert response.status_code in [401, 403, 422]

    def test_users_activity_empty(self, client):
        """Test users returns empty list for empty database."""
        response = client.get("/api/dashboard/users")
        assert response.status_code == 200
        data = response.json()
        assert data["users"] == []
        assert data["total"] == 0

    def test_users_activity_with_data(self, client, sample_data):
        """Test users returns correct aggregates."""
        response = client.get("/api/dashboard/users")
        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 3

        user1 = next(u for u in data["users"] if u["user_id"] == 1)
        assert user1["username"] == "john"
        assert user1["is_active"] is True
        assert user1["total_mappings"] == 2

    @pytest.mark.asyncio
    async def test_users_activity_no_syncs(self, test_session):
        """Test handles users with no sync activity."""
        user = User(
            id=99,
            username="new_user",
            bookwyrm_username="new_bw",
            bookwyrm_password=b"encrypted",
            is_active=True,
        )
        test_session.add(user)
        await test_session.commit()

        from src.auth.dependencies import get_current_user
        from src.auth.middleware import verify_api_key

        app = get_test_app()

        async def override_get_db():
            yield test_session

        async def override_verify_api_key():
            return {"user_id": user.id, "scopes": ["admin"], "api_key_id": 1}

        async def override_get_current_user():
            return user

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[verify_api_key] = override_verify_api_key
        app.dependency_overrides[get_current_user] = override_get_current_user

        with TestClient(app) as client:
            response = client.get("/api/dashboard/users")
            assert response.status_code == 200
            data = response.json()

            new_user = next(u for u in data["users"] if u["user_id"] == 99)
            assert new_user["total_syncs"] == 0
            assert new_user["successful_syncs"] == 0
            assert new_user["failed_syncs"] == 0


@pytest.mark.asyncio
async def test_recent_syncs_query_builder_filters_correctly(test_session, sample_data):
    where_clause = build_recent_syncs_where_clause(user_id=1, success=True)
    total = await test_session.scalar(recent_syncs_total_query(where_clause))
    assert total == 10


def test_dashboard_stats_serializer_rounds_success_rate():
    stats = serialize_dashboard_stats(
        total_users=2,
        active_users=1,
        total_mappings=3,
        manual_mapped=1,
        total_syncs=3,
        successful_syncs=2,
        pending_failures=1,
        last_sync_time=None,
    )
    assert stats.sync_success_rate == 66.67
    assert stats.failed_syncs == 1

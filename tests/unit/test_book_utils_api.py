"""
Unit tests for book utilities API endpoints.

Tests unmatched books and BookWyrm search endpoints.
"""

from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, User
from src.database.session import get_db

# Test database setup
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"
TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


# Override conftest.py autouse fixture
@pytest.fixture(autouse=True)
def setup_test_env(monkeypatch):
    """Set up test environment variables for all tests in this module."""
    monkeypatch.setenv("ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("ABS_URL", "http://localhost:8080")
    monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")


def get_test_app():
    """Create a fresh app instance for testing to avoid import-time initialization issues."""
    from src.app_factory import create_app

    return create_app()


@pytest.fixture
async def test_engine():
    """Create test database engine with unique in-memory database."""
    # Use empty string for truly in-memory database (not shared)
    # Each engine gets its own isolated in-memory database
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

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
def client(test_session):
    """Create test client with database override."""
    app = get_test_app()

    async def override_get_db():
        yield test_session

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
async def test_user(test_session):
    """Create test user in database."""
    user = User(
        username="test_user",
        abs_password=encrypt_password("test_password"),
        bookwyrm_username="bw_test_user",
        bookwyrm_password=encrypt_password("bw_test_password"),
        is_active=True,
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    return user


# Test unmatched books endpoint


@patch("src.api.book_utils.AudiobookshelfClient")
def test_get_unmatched_books_success(mock_abs_class, client, test_user):
    """Test successful retrieval of unmatched books."""
    # Mock the ABS client
    mock_abs_instance = MagicMock()
    mock_abs_instance._login = AsyncMock()
    mock_abs_instance.get_library_items = AsyncMock(
        return_value=[
            {
                "id": "item1",
                "media": {
                    "metadata": {
                        "title": "Dune",
                        "authorName": "Frank Herbert",
                        "isbn": "9780441013593",
                    },
                    "duration": 18720.0,
                },
            }
        ]
    )
    mock_abs_class.return_value = mock_abs_instance

    response = client.get(f"/api/users/{test_user.id}/unmatched-books")

    assert response.status_code == 200
    data = response.json()

    assert "unmatched_books" in data
    assert "total" in data
    assert data["total"] == 1
    assert len(data["unmatched_books"]) == 1

    book = data["unmatched_books"][0]
    assert book["id"] == "item1"
    assert book["title"] == "Dune"
    assert book["author"] == "Frank Herbert"
    assert book["isbn"] == "9780441013593"


@patch("src.api.book_utils.AudiobookshelfClient")
def test_get_unmatched_books_empty(mock_abs_class, client, test_user):
    """Test unmatched books when library is empty."""
    mock_abs_instance = MagicMock()
    mock_abs_instance._login = AsyncMock()
    mock_abs_instance.get_library_items = AsyncMock(return_value=[])
    mock_abs_class.return_value = mock_abs_instance

    response = client.get(f"/api/users/{test_user.id}/unmatched-books")

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 0
    assert len(data["unmatched_books"]) == 0


def test_get_unmatched_books_user_not_found(client):
    """Test unmatched books with nonexistent user."""
    response = client.get("/api/users/99999/unmatched-books")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@patch("src.api.book_utils.AudiobookshelfClient")
def test_get_unmatched_books_abs_auth_error(mock_abs_class, client, test_user):
    """Test handling of ABS authentication error."""
    mock_abs_instance = MagicMock()
    mock_abs_instance._login = AsyncMock(side_effect=Exception("Authentication failed"))
    mock_abs_class.return_value = mock_abs_instance

    response = client.get(f"/api/users/{test_user.id}/unmatched-books")

    assert response.status_code == 500
    assert "Failed to authenticate with Audiobookshelf" in response.json()["detail"]


# Test BookWyrm search endpoint


@patch("src.api.book_utils.BookWyrmSession")
@patch("src.api.book_utils.BookWyrmClient")
def test_search_bookwyrm_success(
    mock_bw_client_class, mock_session_class, client, test_user
):
    """Test successful BookWyrm search."""
    # Mock the BookWyrm client and service
    from src.bookwyrm.models import BookWyrmBook

    mock_session = MagicMock()
    mock_session.initialize = AsyncMock()
    mock_session_class.return_value = mock_session

    mock_bw_client = MagicMock()
    mock_bw_client.search_book = AsyncMock(
        return_value=[
            BookWyrmBook(
                id=12345,
                title="Dune",
                author="Frank Herbert",
                isbn="9780441013593",
                cover_url=None,
            )
        ]
    )
    mock_bw_client_class.return_value = mock_bw_client

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "Dune", "author": "Frank Herbert", "isbn": None},
    )

    assert response.status_code == 200
    data = response.json()

    assert "results" in data
    assert "total" in data
    assert data["total"] >= 1

    result = data["results"][0]
    assert result["id"] == "12345"
    assert result["title"] == "Dune"
    assert result["author"] == "Frank Herbert"
    assert "confidence" in result


@patch("src.api.book_utils.BookWyrmSession")
@patch("src.api.book_utils.BookWyrmClient")
def test_search_bookwyrm_with_isbn(
    mock_bw_client_class, mock_session_class, client, test_user
):
    """Test BookWyrm search with ISBN."""
    from src.bookwyrm.models import BookWyrmBook

    mock_session = MagicMock()
    mock_session.initialize = AsyncMock()
    mock_session_class.return_value = mock_session

    mock_bw_client = MagicMock()
    mock_bw_client.get_book_by_isbn = AsyncMock(
        return_value=BookWyrmBook(
            id=12345,
            title="Dune",
            author="Frank Herbert",
            isbn="9780441013593",
            cover_url=None,
        )
    )
    mock_bw_client_class.return_value = mock_bw_client

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "Dune", "author": "Frank Herbert", "isbn": "9780441013593"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 1
    assert data["results"][0]["confidence"] == 0.99  # ISBN match = high confidence


@patch("src.api.book_utils.BookWyrmSession")
@patch("src.api.book_utils.BookWyrmClient")
def test_search_bookwyrm_no_results(
    mock_bw_client_class, mock_session_class, client, test_user
):
    """Test BookWyrm search with no results."""
    mock_session = MagicMock()
    mock_session.initialize = AsyncMock()
    mock_session_class.return_value = mock_session

    mock_bw_client = MagicMock()
    mock_bw_client.search_book = AsyncMock(return_value=[])
    mock_bw_client_class.return_value = mock_bw_client

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "Nonexistent Book", "author": "Unknown Author"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] == 0
    assert len(data["results"]) == 0


def test_search_bookwyrm_user_not_found(client):
    """Test BookWyrm search with nonexistent user."""
    response = client.post(
        "/api/users/99999/search-bookwyrm",
        json={"title": "Dune", "author": "Frank Herbert"},
    )

    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_search_bookwyrm_missing_title(client, test_user):
    """Test BookWyrm search with missing title."""
    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"author": "Frank Herbert"},  # Missing title
    )

    assert response.status_code == 422  # Validation error


def test_search_bookwyrm_empty_title(client, test_user):
    """Test BookWyrm search with empty title."""
    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "", "author": "Frank Herbert"},  # Empty title
    )

    assert response.status_code == 422  # Validation error


@patch("src.api.book_utils.BookWyrmSession")
@patch("src.api.book_utils.BookWyrmClient")
def test_search_bookwyrm_without_author(
    mock_bw_client_class, mock_session_class, client, test_user
):
    """Test BookWyrm search without author."""
    from src.bookwyrm.models import BookWyrmBook

    mock_session = MagicMock()
    mock_session.initialize = AsyncMock()
    mock_session_class.return_value = mock_session

    mock_bw_client = MagicMock()
    mock_bw_client.search_book = AsyncMock(
        return_value=[
            BookWyrmBook(
                id=12345,
                title="Dune",
                author="Frank Herbert",
                isbn=None,
                cover_url=None,
            )
        ]
    )
    mock_bw_client_class.return_value = mock_bw_client

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "Dune"},  # No author
    )

    assert response.status_code == 200
    data = response.json()

    assert data["total"] >= 1


@patch("src.api.book_utils.BookWyrmSession")
def test_search_bookwyrm_error_handling(mock_session_class, client, test_user):
    """Test BookWyrm search error handling."""
    mock_session_class.side_effect = Exception("BookWyrm connection error")

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "Dune", "author": "Frank Herbert"},
    )

    assert response.status_code == 500
    assert "Failed to search BookWyrm" in response.json()["detail"]


@patch("src.api.book_utils.AudiobookshelfClient")
async def test_get_unmatched_books_with_mappings(
    mock_abs_class, client, test_user, test_session
):
    """Test unmatched books excludes mapped books."""
    # Add a mapping
    mapping = BookMapping(
        user_id=test_user.id,
        abs_library_item_id="item1",
        bookwyrm_book_id="12345",
        confidence_score=0.99,
        is_manual=False,
    )
    test_session.add(mapping)
    await test_session.commit()

    # Mock ABS client
    mock_abs_instance = MagicMock()
    mock_abs_instance._login = AsyncMock()
    mock_abs_instance.get_library_items = AsyncMock(
        return_value=[
            {
                "id": "item1",  # This one is mapped
                "media": {
                    "metadata": {"title": "Dune", "authorName": "Frank Herbert"},
                    "duration": 18720.0,
                },
            },
            {
                "id": "item2",  # This one is not mapped
                "media": {
                    "metadata": {"title": "Foundation", "authorName": "Isaac Asimov"},
                    "duration": 14400.0,
                },
            },
        ]
    )
    mock_abs_class.return_value = mock_abs_instance

    response = client.get(f"/api/users/{test_user.id}/unmatched-books")

    assert response.status_code == 200
    data = response.json()

    # Should only return item2
    assert data["total"] == 1
    assert data["unmatched_books"][0]["id"] == "item2"


@patch("src.api.book_utils.BookWyrmSession")
@patch("src.api.book_utils.BookWyrmClient")
def test_search_bookwyrm_unicode_characters(
    mock_bw_client_class, mock_session_class, client, test_user
):
    """Test BookWyrm search with unicode characters."""
    from src.bookwyrm.models import BookWyrmBook

    mock_session = MagicMock()
    mock_session.initialize = AsyncMock()
    mock_session_class.return_value = mock_session

    mock_bw_client = MagicMock()
    mock_bw_client.search_book = AsyncMock(
        return_value=[
            BookWyrmBook(
                id=12345,
                title="日本語のタイトル",
                author="François Müller",
                isbn=None,
                cover_url=None,
            )
        ]
    )
    mock_bw_client_class.return_value = mock_bw_client

    response = client.post(
        f"/api/users/{test_user.id}/search-bookwyrm",
        json={"title": "日本語のタイトル", "author": "François Müller"},
    )

    assert response.status_code == 200
    data = response.json()

    assert data["results"][0]["title"] == "日本語のタイトル"
    assert data["results"][0]["author"] == "François Müller"

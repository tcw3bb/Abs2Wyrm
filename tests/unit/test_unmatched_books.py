"""
Unit tests for UnmatchedBooksService.

Tests finding unmatched books between ABS and BookWyrm mappings.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.audiobookshelf.client import AudiobookshelfClient
from src.database.models import Base, BookMapping, User
from src.services.unmatched_books import UnmatchedBooksService

# Test fixtures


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
async def test_session(test_engine):
    """Create test database session."""
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )

    async with async_session() as session:
        yield session


@pytest.fixture
async def test_user(test_session):
    """Create a test user in the database."""
    user = User(
        username="test_user",
        abs_password=b"encrypted_password",
        bookwyrm_username="bw_user",
        bookwyrm_password=b"encrypted_bw_password",
        is_active=True,
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    return user


@pytest.fixture
def mock_abs_client():
    """Create mock AudiobookshelfClient."""
    client = MagicMock(spec=AudiobookshelfClient)
    client.get_library_items = AsyncMock()
    return client


@pytest.fixture
def sample_abs_items():
    """Sample ABS library items."""
    return [
        {
            "id": "item1",
            "media": {
                "metadata": {
                    "title": "Dune",
                    "authorName": "Frank Herbert",
                    "isbn": "9780441013593",
                    "asin": "B00B7NPRY8",
                },
                "duration": 18720.0,
            },
        },
        {
            "id": "item2",
            "media": {
                "metadata": {
                    "title": "Foundation",
                    "authorName": "Isaac Asimov",
                    "isbn": "9780553293357",
                },
                "duration": 14400.0,
            },
        },
        {
            "id": "item3",
            "media": {
                "metadata": {
                    "title": "The Hobbit",
                    "authorName": "J.R.R. Tolkien",
                },
                "duration": 36000.0,
            },
        },
    ]


# Tests


@pytest.mark.asyncio
async def test_get_unmatched_books_all_unmatched(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test getting unmatched books when none are mapped."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 3
    assert unmatched[0]["id"] == "item1"
    assert unmatched[0]["title"] == "Dune"
    assert unmatched[0]["author"] == "Frank Herbert"
    assert unmatched[0]["isbn"] == "9780441013593"
    assert unmatched[0]["asin"] == "B00B7NPRY8"
    assert unmatched[0]["duration"] == 18720.0

    assert unmatched[1]["id"] == "item2"
    assert unmatched[1]["title"] == "Foundation"

    assert unmatched[2]["id"] == "item3"
    assert unmatched[2]["title"] == "The Hobbit"


@pytest.mark.asyncio
async def test_get_unmatched_books_some_mapped(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test getting unmatched books when some are already mapped."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    # Map one book
    mapping = BookMapping(
        user_id=test_user.id,
        abs_library_item_id="item1",
        bookwyrm_book_id="12345",
        confidence_score=0.99,
        is_manual=False,
    )
    test_session.add(mapping)
    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 2
    assert unmatched[0]["id"] == "item2"
    assert unmatched[1]["id"] == "item3"


@pytest.mark.asyncio
async def test_get_unmatched_books_all_mapped(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test getting unmatched books when all are mapped."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    # Map all books
    for i, item in enumerate(sample_abs_items, start=1):
        mapping = BookMapping(
            user_id=test_user.id,
            abs_library_item_id=item["id"],
            bookwyrm_book_id=str(10000 + i),
            confidence_score=0.95,
            is_manual=False,
        )
        test_session.add(mapping)

    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 0


@pytest.mark.asyncio
async def test_get_unmatched_books_empty_library(
    mock_abs_client, test_session, test_user
):
    """Test getting unmatched books when library is empty."""
    mock_abs_client.get_library_items.return_value = []

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 0


@pytest.mark.asyncio
async def test_get_unmatched_books_missing_metadata(
    mock_abs_client, test_session, test_user
):
    """Test handling items with missing metadata."""
    items_with_missing = [
        {
            "id": "item1",
            "media": {
                "metadata": {
                    "title": "Complete Book",
                    "authorName": "Author Name",
                },
                "duration": 10000.0,
            },
        },
        {
            "id": "item2",
            "media": {
                "metadata": {},  # Missing metadata
                "duration": 15000.0,
            },
        },
        {
            "id": "item3",
            # Missing media field entirely
        },
    ]

    mock_abs_client.get_library_items.return_value = items_with_missing

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    # Should get all items, with defaults for missing fields
    assert len(unmatched) == 3
    assert unmatched[0]["title"] == "Complete Book"
    assert unmatched[1]["title"] == "Unknown"
    assert unmatched[2]["title"] == "Unknown"


@pytest.mark.asyncio
async def test_get_unmatched_books_multiple_users(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test that mappings are user-specific."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    # Create another user
    user2 = User(
        username="user2",
        abs_password=b"encrypted_password2",
        bookwyrm_username="bw_user2",
        bookwyrm_password=b"encrypted_bw_password2",
        is_active=True,
    )
    test_session.add(user2)
    await test_session.commit()
    await test_session.refresh(user2)

    # Map one book for user1
    mapping1 = BookMapping(
        user_id=test_user.id,
        abs_library_item_id="item1",
        bookwyrm_book_id="12345",
        confidence_score=0.99,
        is_manual=False,
    )
    test_session.add(mapping1)

    # Map a different book for user2
    mapping2 = BookMapping(
        user_id=user2.id,
        abs_library_item_id="item2",
        bookwyrm_book_id="67890",
        confidence_score=0.98,
        is_manual=False,
    )
    test_session.add(mapping2)
    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)

    # User 1 should see item2 and item3 as unmatched
    unmatched1 = await service.get_unmatched_books(test_user.id)
    assert len(unmatched1) == 2
    assert unmatched1[0]["id"] == "item2"
    assert unmatched1[1]["id"] == "item3"

    # User 2 should see item1 and item3 as unmatched
    unmatched2 = await service.get_unmatched_books(user2.id)
    assert len(unmatched2) == 2
    assert unmatched2[0]["id"] == "item1"
    assert unmatched2[1]["id"] == "item3"


@pytest.mark.asyncio
async def test_get_unmatched_books_null_fields(
    mock_abs_client, test_session, test_user
):
    """Test handling of null ISBN and ASIN fields."""
    items = [
        {
            "id": "item1",
            "media": {
                "metadata": {
                    "title": "Book Without ISBN",
                    "authorName": "Author Name",
                    "isbn": None,
                    "asin": None,
                },
                "duration": 10000.0,
            },
        }
    ]

    mock_abs_client.get_library_items.return_value = items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 1
    assert unmatched[0]["isbn"] is None
    assert unmatched[0]["asin"] is None


@pytest.mark.asyncio
async def test_get_unmatched_books_with_manual_mapping(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test that manually mapped books are excluded."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    # Create manual mapping
    mapping = BookMapping(
        user_id=test_user.id,
        abs_library_item_id="item2",
        bookwyrm_book_id="55555",
        confidence_score=1.0,
        is_manual=True,
    )
    test_session.add(mapping)
    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 2
    assert unmatched[0]["id"] == "item1"
    assert unmatched[1]["id"] == "item3"


@pytest.mark.asyncio
async def test_get_unmatched_books_handles_malformed_item(
    mock_abs_client, test_session, test_user
):
    """Test that malformed items are skipped gracefully."""
    items = [
        {
            "id": "good_item",
            "media": {
                "metadata": {
                    "title": "Good Book",
                    "authorName": "Good Author",
                },
                "duration": 10000.0,
            },
        },
        {
            # Completely malformed item - will raise exception during parsing
            "id": "bad_item",
            "media": None,  # Will cause exception
        },
        {
            "id": "another_good_item",
            "media": {
                "metadata": {
                    "title": "Another Good Book",
                    "authorName": "Another Author",
                },
                "duration": 15000.0,
            },
        },
    ]

    mock_abs_client.get_library_items.return_value = items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    # Should skip bad item and return good ones
    assert len(unmatched) == 2
    assert unmatched[0]["id"] == "good_item"
    assert unmatched[1]["id"] == "another_good_item"


@pytest.mark.asyncio
async def test_get_unmatched_books_zero_duration(
    mock_abs_client, test_session, test_user
):
    """Test handling of books with zero or missing duration."""
    items = [
        {
            "id": "item1",
            "media": {
                "metadata": {
                    "title": "No Duration Book",
                    "authorName": "Author",
                },
                # Missing duration field
            },
        }
    ]

    mock_abs_client.get_library_items.return_value = items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 1
    assert unmatched[0]["duration"] == 0.0


@pytest.mark.asyncio
async def test_get_unmatched_books_logs_correctly(
    mock_abs_client, test_session, test_user, sample_abs_items, caplog
):
    """Test that appropriate log messages are generated."""
    import logging

    caplog.set_level(logging.INFO)

    mock_abs_client.get_library_items.return_value = sample_abs_items

    # Map one book
    mapping = BookMapping(
        user_id=test_user.id,
        abs_library_item_id="item1",
        bookwyrm_book_id="12345",
        confidence_score=0.99,
        is_manual=False,
    )
    test_session.add(mapping)
    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)
    await service.get_unmatched_books(test_user.id)

    # Check log messages
    assert "Fetching library items for user" in caplog.text
    assert "Found 2 unmatched books" in caplog.text


@pytest.mark.asyncio
async def test_get_unmatched_books_preserves_order(
    mock_abs_client, test_session, test_user, sample_abs_items
):
    """Test that book order is preserved from ABS response."""
    mock_abs_client.get_library_items.return_value = sample_abs_items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    # Should preserve order from ABS
    assert unmatched[0]["id"] == "item1"
    assert unmatched[1]["id"] == "item2"
    assert unmatched[2]["id"] == "item3"


@pytest.mark.asyncio
async def test_get_unmatched_books_unicode_handling(
    mock_abs_client, test_session, test_user
):
    """Test handling of unicode characters in metadata."""
    items = [
        {
            "id": "item1",
            "media": {
                "metadata": {
                    "title": "日本語のタイトル",  # Japanese
                    "authorName": "François Müller",  # Accents
                    "isbn": "9780123456789",
                },
                "duration": 10000.0,
            },
        }
    ]

    mock_abs_client.get_library_items.return_value = items

    service = UnmatchedBooksService(mock_abs_client, test_session)
    unmatched = await service.get_unmatched_books(test_user.id)

    assert len(unmatched) == 1
    assert unmatched[0]["title"] == "日本語のタイトル"
    assert unmatched[0]["author"] == "François Müller"


@pytest.mark.asyncio
async def test_get_unmatched_books_large_library(
    mock_abs_client, test_session, test_user
):
    """Test handling of large library (performance test)."""
    # Generate 1000 items
    large_library = []
    for i in range(1000):
        large_library.append(
            {
                "id": f"item{i}",
                "media": {
                    "metadata": {
                        "title": f"Book {i}",
                        "authorName": f"Author {i}",
                    },
                    "duration": 10000.0 + i,
                },
            }
        )

    mock_abs_client.get_library_items.return_value = large_library

    # Map 100 books
    for i in range(100):
        mapping = BookMapping(
            user_id=test_user.id,
            abs_library_item_id=f"item{i}",
            bookwyrm_book_id=str(10000 + i),
            confidence_score=0.95,
            is_manual=False,
        )
        test_session.add(mapping)

    await test_session.commit()

    service = UnmatchedBooksService(mock_abs_client, test_session)
    # Test with explicit pagination - default limit is 100 for security (DB-07)
    unmatched = await service.get_unmatched_books(test_user.id, skip=0, limit=500)

    # Should have 500 unmatched books (limited by pagination for security)
    assert len(unmatched) == 500
    assert unmatched[0]["id"] == "item100"  # First unmatched after mapping

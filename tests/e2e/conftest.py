"""
E2E test fixtures and configuration.

Provides mock servers, test database, and background worker fixtures
for end-to-end testing of the complete sync workflow.
"""

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.database.encryption import encrypt_password
from src.database.models import Base, BookMapping, User
from src.sync.pause_detector import PauseDetector
from tests.mocks.mock_abs_server import MockABSServer


@pytest.fixture
async def test_db_engine():
    """Create in-memory test database engine."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )

    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Cleanup
    await engine.dispose()


@pytest.fixture
async def test_db_session(test_db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async_session = async_sessionmaker(
        test_db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session() as session:
        yield session


@pytest.fixture
def test_db_factory(test_db_engine):
    """Create database session factory for worker."""

    async def factory():
        async_session = async_sessionmaker(
            test_db_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with async_session() as session:
            yield session

    return factory


@pytest.fixture
async def test_users(test_db_session, valid_env):
    """Create test users in database."""
    users = []

    # User 1: Alice with default settings
    user1 = User(
        username="alice_abs",
        abs_password=encrypt_password("password123"),
        bookwyrm_username="alice_bw",
        bookwyrm_password=encrypt_password("bw_password123"),
        auto_add_books=True,
        pause_detection_minutes=2,
        min_progress_change=5,
        is_active=True,
    )
    test_db_session.add(user1)

    # User 2: Bob with different settings
    user2 = User(
        username="bob_abs",
        abs_password=encrypt_password("password456"),
        bookwyrm_username="bob_bw",
        bookwyrm_password=encrypt_password("bw_password456"),
        auto_add_books=False,
        pause_detection_minutes=5,
        min_progress_change=10,
        is_active=True,
    )
    test_db_session.add(user2)

    await test_db_session.commit()
    await test_db_session.refresh(user1)
    await test_db_session.refresh(user2)

    users = [user1, user2]

    return users


@pytest.fixture
async def mock_abs_server(aiohttp_server):
    """Create mock Audiobookshelf server with WebSocket support."""
    server = MockABSServer(port=0)  # Dynamic port
    await server.start()

    yield server

    await server.stop()


@pytest.fixture
async def mock_bookwyrm_server(aiohttp_server):
    """Create mock BookWyrm server for progress updates."""
    # Track all progress updates
    progress_updates = []
    finished_books = []

    async def update_progress_handler(request):
        """Handle progress update requests."""
        data = await request.post()
        book_id = data.get("book_id")
        percentage = data.get("percentage")

        progress_updates.append(
            {
                "book_id": book_id,
                "percentage": int(percentage) if percentage else None,
                "timestamp": asyncio.get_event_loop().time(),
            }
        )
        return web.json_response({"status": "ok"})

    async def mark_finished_handler(request):
        """Handle book finished requests."""
        data = await request.post()
        book_id = data.get("book_id")

        finished_books.append(
            {"book_id": book_id, "timestamp": asyncio.get_event_loop().time()}
        )
        return web.json_response({"status": "ok"})

    async def login_handler(request):
        """Handle login requests."""
        return web.Response(
            status=302,
            headers={
                "Location": "/",
                "Set-Cookie": "sessionid=test-session; Path=/",
            },
        )

    async def get_login_handler(request):
        """Handle GET /login."""
        return web.Response(
            status=200,
            headers={"Set-Cookie": "csrftoken=test-csrf; Path=/"},
            text='<form><input name="csrfmiddlewaretoken" value="test-csrf"/></form>',
        )

    # Create test app
    app = web.Application()
    app.router.add_get("/login", get_login_handler)
    app.router.add_post("/login", login_handler)
    app.router.add_post("/reading-status/start", update_progress_handler)
    app.router.add_post("/reading-status/update", update_progress_handler)
    app.router.add_post("/reading-status/finish", mark_finished_handler)

    # Attach tracking lists to app for test access
    app["progress_updates"] = progress_updates
    app["finished_books"] = finished_books

    server = await aiohttp_server(app)

    yield server

    await server.close()


@pytest.fixture
def mock_bookwyrm_client():
    """Create mock BookWyrm client."""
    client = AsyncMock()
    client.update_progress = AsyncMock(return_value=True)
    client.mark_finished = AsyncMock(return_value=True)
    client.add_to_shelf = AsyncMock(return_value=True)
    client.search_book = AsyncMock(return_value=[])
    return client


@pytest.fixture
def mock_book_matcher():
    """Create mock book matcher."""
    matcher = MagicMock()

    # Default: return None (no match)
    async def default_match(abs_book):
        from src.matching.book_matcher import ConfidenceBreakdown, MatchResult

        return MatchResult(
            success=False,
            book_id=None,
            confidence=ConfidenceBreakdown(
                isbn_match=0.0,
                title_match=0.0,
                author_match=0.0,
                score=0.0,
            ),
        )

    matcher.match_book = AsyncMock(side_effect=default_match)

    return matcher


@pytest.fixture
def pause_detector():
    """Create pause detector for testing."""
    return PauseDetector(
        inactivity_threshold=120,  # 2 minutes
        progress_delta_threshold=0.05,  # 5%
        min_sync_interval=60,  # 1 minute
    )


@pytest.fixture
async def sync_worker_fixture(
    test_db_factory, mock_abs_server, mock_bookwyrm_client, mock_book_matcher
):
    """
    Create a background worker fixture for E2E tests.

    Note: This is a simplified mock worker for testing. The real worker
    would be imported from src.worker.sync_worker.
    """
    # For E2E tests, we'll use direct ProgressSyncer calls instead of
    # a full background worker to have more control over the test flow.
    # A full worker integration would require more complex async coordination.

    worker_mock = AsyncMock()
    worker_mock.start = AsyncMock()
    worker_mock.stop = AsyncMock()
    worker_mock.is_running = True

    return worker_mock


@pytest.fixture
def mock_audiobookshelf_client():
    """Create mock Audiobookshelf client for E2E tests."""
    mock = AsyncMock()
    mock.get_library_items = AsyncMock(return_value=[])
    mock.get_book_metadata = AsyncMock(return_value={})
    mock.get_user_progress = AsyncMock(return_value=[])
    return mock


@pytest.fixture
async def progress_syncer_fixture(
    test_db_session,
    mock_bookwyrm_client,
    mock_book_matcher,
    pause_detector,
    mock_audiobookshelf_client,
):
    """Create ProgressSyncer for E2E tests."""
    from src.sync.progress_syncer import ProgressSyncer

    syncer = ProgressSyncer(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        pause_detector=pause_detector,
        db_session=test_db_session,
        audiobookshelf_client=mock_audiobookshelf_client,
        auto_add_threshold=0.90,
    )

    return syncer


@pytest.fixture
def create_book_mapping(test_db_session):
    """Helper fixture to create book mappings."""

    async def _create_mapping(
        user_id: int,
        abs_book_id: str,
        bookwyrm_book_id: str,
        confidence_score: float = 1.0,
        is_manual: bool = False,
    ) -> BookMapping:
        mapping = BookMapping(
            user_id=user_id,
            abs_library_item_id=abs_book_id,
            bookwyrm_book_id=bookwyrm_book_id,
            confidence_score=confidence_score,
            is_manual=is_manual,
        )
        test_db_session.add(mapping)
        await test_db_session.commit()
        await test_db_session.refresh(mapping)
        return mapping

    return _create_mapping


@pytest.fixture
def sample_abs_book():
    """Sample Audiobookshelf book metadata."""
    return {
        "id": "abs_book_123",
        "title": "The Great Gatsby",
        "author": "F. Scott Fitzgerald",
        "isbn": "9780743273565",
    }


@pytest.fixture
def sample_abs_book_no_isbn():
    """Sample Audiobookshelf book without ISBN."""
    return {
        "id": "abs_book_456",
        "title": "1984",
        "author": "George Orwell",
    }


def create_match_result(
    success: bool, book_id: int | None, score: float
) -> Any:  # MatchResult imported conditionally below
    """
    Helper to create MatchResult for testing.

    Args:
        success: Whether match succeeded
        book_id: BookWyrm book ID
        score: Confidence score (0.0-1.0)

    Returns:
        MatchResult object
    """
    from datetime import datetime

    from src.matching.book_matcher import MatchResult, MatchStrategy
    from src.matching.confidence import ConfidenceLevel, ConfidenceScore

    # Determine confidence level from score
    if score >= 0.95:
        level = ConfidenceLevel.VERY_HIGH
        action = "auto_add"
    elif score >= 0.90:
        level = ConfidenceLevel.HIGH
        action = "auto_add"
    elif score >= 0.80:
        level = ConfidenceLevel.MEDIUM
        action = "suggest"
    else:
        level = ConfidenceLevel.LOW
        action = "skip"

    confidence = ConfidenceScore(
        score=score,
        level=level,
        strategy="test_strategy",
        details={"test": True},
        action=action,
    )

    return MatchResult(
        success=success,
        book_id=book_id,
        confidence=confidence,
        strategy=(
            MatchStrategy.ISBN_EXACT
            if score >= 0.95
            else MatchStrategy.TITLE_AUTHOR_FUZZY
        ),
        candidates=[],
        timestamp=datetime.now(UTC),
    )

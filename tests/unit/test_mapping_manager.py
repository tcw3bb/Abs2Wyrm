"""
Unit tests for MappingManager.

Tests book mapping creation, ABS Quick Match fallback, and confidence thresholds.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.models import LibraryMetadata
from src.database.models import BookMapping, User
from src.matching.book_matcher import MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceLevel, ConfidenceScore
from src.sync.mapping_manager import MappingManager


@pytest.fixture
def mock_db_session():
    session = AsyncMock(spec=AsyncSession)
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=result)
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def mock_bookwyrm_client():
    client = AsyncMock()
    client.add_to_shelf = AsyncMock()
    return client


@pytest.fixture
def mock_abs_client():
    client = AsyncMock()
    return client


@pytest.fixture
def mock_book_matcher():
    return AsyncMock()


@pytest.fixture
def mock_user():
    user = MagicMock(spec=User)
    user.id = 1
    user.auto_add_books = True
    return user


@pytest.fixture
def manager(mock_bookwyrm_client, mock_book_matcher, mock_db_session, mock_abs_client):
    return MappingManager(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        db_session=mock_db_session,
        audiobookshelf_client=mock_abs_client,
        auto_add_threshold=0.8,
    )


def _no_match() -> MatchResult:
    return MatchResult(
        success=False,
        book_id=None,
        confidence=ConfidenceScore(
            score=0.0,
            level=ConfidenceLevel.LOW,
            strategy="fuzzy",
            details={},
            action="skip",
        ),
        strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
        candidates=[],
        timestamp=datetime.now(UTC),
    )


def _high_match(book_id: int = 42) -> MatchResult:
    return MatchResult(
        success=True,
        book_id=book_id,
        confidence=ConfidenceScore(
            score=0.95,
            level=ConfidenceLevel.HIGH,
            strategy="isbn_exact",
            details={},
            action="auto_add",
        ),
        strategy=MatchStrategy.ISBN_EXACT,
        candidates=[],
        timestamp=datetime.now(UTC),
    )


def _make_user_result(user: MagicMock, db_session: AsyncMock) -> None:
    """Configure db_session to return None for mapping lookup, then user."""
    no_mapping = MagicMock()
    no_mapping.scalar_one_or_none.return_value = None
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = user
    db_session.execute.side_effect = [no_mapping, user_result]


class TestQuickMatchFallback:
    """Tests for ABS Quick Match fallback when fuzzy match fails with no ISBN/ASIN."""

    @pytest.mark.asyncio
    async def test_quick_match_triggered_when_no_identifiers(
        self, manager, mock_db_session, mock_book_matcher, mock_abs_client, mock_user
    ):
        """Quick Match should trigger when primary match fails and no ISBN/ASIN."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "abs-item-1",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": None,
            "asin": None,
        }

        enriched = LibraryMetadata(
            id="abs-item-1",
            title="Gateway",
            author="Craig Alanson",
            isbn="9781234567890",
            asin=None,
            cover_url=None,
        )
        mock_abs_client.match_library_item = AsyncMock(return_value={"updated": True})
        mock_abs_client.get_library_metadata = AsyncMock(return_value=enriched)

        # First call fails, second succeeds after Quick Match enriches ISBN
        mock_book_matcher.match_book = AsyncMock(
            side_effect=[_no_match(), _high_match()]
        )

        # Make _create_mapping work
        created_mapping = MagicMock(spec=BookMapping)
        created_mapping.id = 10
        mock_db_session.refresh = AsyncMock(side_effect=lambda m: None)

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = True
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            settings.book_create_approval_secret = None
            mock_settings.return_value = settings

            with patch.object(manager, "_create_mapping", return_value=created_mapping):
                result = await manager.get_or_create_mapping(
                    user_id=1, abs_book=abs_book
                )

        mock_abs_client.match_library_item.assert_called_once_with(
            "abs-item-1",
            provider="audible",
            override_cover=False,
            override_details=True,
        )
        mock_abs_client.get_library_metadata.assert_called_once_with("abs-item-1")
        assert mock_book_matcher.match_book.call_count == 2
        assert result is not None

    @pytest.mark.asyncio
    async def test_quick_match_skipped_when_isbn_present(
        self, manager, mock_db_session, mock_book_matcher, mock_abs_client, mock_user
    ):
        """Quick Match should NOT trigger when book already has an ISBN."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "abs-item-2",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": "9780345475961",
            "asin": None,
        }
        mock_book_matcher.match_book = AsyncMock(return_value=_no_match())

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = True
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            settings.book_create_approval_secret = None
            mock_settings.return_value = settings

            await manager.get_or_create_mapping(user_id=1, abs_book=abs_book)

        mock_abs_client.match_library_item.assert_not_called()

    @pytest.mark.asyncio
    async def test_quick_match_skipped_when_disabled(
        self, manager, mock_db_session, mock_book_matcher, mock_abs_client, mock_user
    ):
        """Quick Match should NOT trigger when enable_abs_quick_match=False."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "abs-item-3",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": None,
            "asin": None,
        }
        mock_book_matcher.match_book = AsyncMock(return_value=_no_match())

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = False
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            settings.book_create_approval_secret = None
            mock_settings.return_value = settings

            await manager.get_or_create_mapping(user_id=1, abs_book=abs_book)

        mock_abs_client.match_library_item.assert_not_called()

    @pytest.mark.asyncio
    async def test_quick_match_no_update_falls_through(
        self, manager, mock_db_session, mock_book_matcher, mock_abs_client, mock_user
    ):
        """When Quick Match returns updated=False, fall through to creation workflow."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "abs-item-4",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": None,
            "asin": None,
        }
        mock_abs_client.match_library_item = AsyncMock(
            return_value={"warning": "No match found"}
        )
        mock_book_matcher.match_book = AsyncMock(return_value=_no_match())

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = True
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            settings.book_create_approval_secret = None
            mock_settings.return_value = settings

            result = await manager.get_or_create_mapping(user_id=1, abs_book=abs_book)

        # Quick Match tried but no update - should return None (no match, no book create)
        assert result is None
        # match_book only called once (no retry since Quick Match found nothing)
        assert mock_book_matcher.match_book.call_count == 1

    @pytest.mark.asyncio
    async def test_quick_match_exception_falls_through(
        self, manager, mock_db_session, mock_book_matcher, mock_abs_client, mock_user
    ):
        """When Quick Match raises an exception, gracefully fall through."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "abs-item-5",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": None,
            "asin": None,
        }
        mock_abs_client.match_library_item = AsyncMock(
            side_effect=Exception("Admin privileges required")
        )
        mock_book_matcher.match_book = AsyncMock(return_value=_no_match())

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = True
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            settings.book_create_approval_secret = None
            mock_settings.return_value = settings

            result = await manager.get_or_create_mapping(user_id=1, abs_book=abs_book)

        assert result is None

    @pytest.mark.asyncio
    async def test_quick_match_success_creates_mapping(
        self,
        manager,
        mock_db_session,
        mock_book_matcher,
        mock_abs_client,
        mock_bookwyrm_client,
        mock_user,
    ):
        """After Quick Match enriches ISBN and retry finds a match, mapping is created."""
        _make_user_result(mock_user, mock_db_session)
        abs_book = {
            "id": "a058c514-abc",
            "title": "Gateway",
            "author": "Craig Alanson",
            "isbn": None,
            "asin": None,
        }

        enriched = LibraryMetadata(
            id="a058c514-abc",
            title="Gateway",
            author="Craig Alanson",
            isbn="9781234500001",
            asin=None,
            cover_url=None,
        )
        mock_abs_client.match_library_item = AsyncMock(return_value={"updated": True})
        mock_abs_client.get_library_metadata = AsyncMock(return_value=enriched)
        mock_book_matcher.match_book = AsyncMock(
            side_effect=[_no_match(), _high_match(book_id=99)]
        )
        mock_bookwyrm_client.add_to_shelf = AsyncMock()

        created_mapping = MagicMock(spec=BookMapping)
        created_mapping.id = 55

        with patch("src.sync.mapping_manager.get_settings") as mock_settings:
            settings = MagicMock()
            settings.enable_abs_quick_match = True
            settings.enable_book_create = False
            settings.book_create_approval_mode = "none"
            settings.bookwyrm_domain = "bookwyrm.example.com"
            mock_settings.return_value = settings

            with patch.object(manager, "_create_mapping", return_value=created_mapping):
                result = await manager.get_or_create_mapping(
                    user_id=1, abs_book=abs_book
                )

        assert result is created_mapping
        mock_bookwyrm_client.add_to_shelf.assert_called_once()

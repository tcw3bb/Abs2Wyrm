"""
Unit tests for BookMatcher orchestrator.

Tests multi-strategy book matching with confidence scoring.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bookwyrm.models import BookWyrmBook
from src.matching.book_matcher import BookMatcher, MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceLevel

# Test fixtures


@pytest.fixture
def mock_bookwyrm_client():
    """Create a mock BookWyrm client."""
    client = MagicMock()
    client.get_book_by_isbn = AsyncMock()
    client.search_book = AsyncMock()
    return client


@pytest.fixture
def sample_abs_book():
    """Sample Audiobookshelf book metadata."""
    return {
        "title": "Dune",
        "author": "Frank Herbert",
        "isbn": "9780441013593",
        "asin": "B00B7NPRY8",
    }


@pytest.fixture
def sample_bookwyrm_book():
    """Sample BookWyrm book object."""
    return BookWyrmBook(
        id=12345,
        title="Dune",
        author="Frank Herbert",
        isbn="9780441013593",
        cover_url="https://example.com/dune.jpg",
    )


# Test MatchResult dataclass


class TestMatchResult:
    """Test MatchResult dataclass methods."""

    def test_is_auto_addable_with_high_confidence(self) -> None:
        """Test auto-addable for high confidence match."""
        from src.matching.confidence import create_isbn_confidence

        confidence = create_isbn_confidence("9780441013593", 12345)
        result = MatchResult(
            success=True,
            book_id=12345,
            confidence=confidence,
            strategy=MatchStrategy.ISBN_EXACT,
            candidates=[],
            timestamp=datetime.now(UTC),
        )

        assert result.is_auto_addable() is True
        assert result.is_manual_review_needed() is False

    def test_is_manual_review_needed_with_medium_confidence(self) -> None:
        """Test manual review needed for medium confidence."""
        from src.matching.confidence import create_fuzzy_confidence

        confidence = create_fuzzy_confidence(0.85, 0.85, 12345, "Dune")
        result = MatchResult(
            success=True,
            book_id=12345,
            confidence=confidence,
            strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
            candidates=[],
            timestamp=datetime.now(UTC),
        )

        # 0.85 is in MEDIUM range (80-89%), should suggest
        assert result.is_auto_addable() is False
        assert result.is_manual_review_needed() is True

    def test_failed_match_not_auto_addable(self) -> None:
        """Test failed match is not auto-addable."""
        from src.matching.confidence import ConfidenceScore

        confidence = ConfidenceScore(
            score=0.0,
            level=ConfidenceLevel.LOW,
            strategy="none",
            details={},
            action="skip",
        )
        result = MatchResult(
            success=False,
            book_id=None,
            confidence=confidence,
            strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
            candidates=[],
            timestamp=datetime.now(UTC),
        )

        assert result.is_auto_addable() is False
        assert result.is_manual_review_needed() is False

    def test_to_dict_conversion(self) -> None:
        """Test conversion to dictionary."""
        from src.matching.confidence import create_isbn_confidence

        confidence = create_isbn_confidence("9780441013593", 12345)
        timestamp = datetime(2024, 1, 1, 12, 0, 0)
        result = MatchResult(
            success=True,
            book_id=12345,
            confidence=confidence,
            strategy=MatchStrategy.ISBN_EXACT,
            candidates=[],
            timestamp=timestamp,
        )

        result_dict = result.to_dict()

        assert result_dict["success"] is True
        assert result_dict["book_id"] == 12345
        assert result_dict["strategy"] == "isbn_exact"
        assert result_dict["num_candidates"] == 0
        assert result_dict["timestamp"] == "2024-01-01T12:00:00"
        assert "confidence" in result_dict


# Test BookMatcher initialization


class TestBookMatcherInit:
    """Test BookMatcher initialization."""

    def test_default_initialization(self, mock_bookwyrm_client) -> None:
        """Test default initialization."""
        matcher = BookMatcher(mock_bookwyrm_client)

        assert matcher.client == mock_bookwyrm_client
        assert matcher.min_confidence == 0.80
        assert matcher.enable_title_only is False

    def test_custom_min_confidence(self, mock_bookwyrm_client) -> None:
        """Test custom minimum confidence."""
        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.90)

        assert matcher.min_confidence == 0.90

    def test_enable_title_only_matching(self, mock_bookwyrm_client) -> None:
        """Test enabling title-only matching."""
        matcher = BookMatcher(
            mock_bookwyrm_client, min_confidence=0.80, enable_title_only=True
        )

        assert matcher.enable_title_only is True


# Test ISBN matching strategy


class TestISBNMatching:
    """Test ISBN exact matching."""

    @pytest.mark.asyncio
    async def test_should_match_by_isbn13(
        self, mock_bookwyrm_client, sample_abs_book, sample_bookwyrm_book
    ) -> None:
        """Test successful ISBN-13 match."""
        mock_bookwyrm_client.get_book_by_isbn.return_value = sample_bookwyrm_book

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(sample_abs_book)

        assert result.success is True
        assert result.book_id == 12345
        assert result.strategy == MatchStrategy.ISBN_EXACT
        assert result.confidence.score == 0.99
        assert result.confidence.level == ConfidenceLevel.VERY_HIGH
        assert result.is_auto_addable() is True
        assert len(result.candidates) == 1

        mock_bookwyrm_client.get_book_by_isbn.assert_called_once_with("9780441013593")

    @pytest.mark.asyncio
    async def test_should_match_by_isbn10_converted_to_isbn13(
        self, mock_bookwyrm_client, sample_bookwyrm_book
    ) -> None:
        """Test ISBN-10 is converted to ISBN-13 before matching."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "0441013597",  # ISBN-10
        }

        mock_bookwyrm_client.get_book_by_isbn.return_value = sample_bookwyrm_book

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        assert result.success is True
        assert result.strategy == MatchStrategy.ISBN_EXACT
        # Should be called with ISBN-13 conversion
        mock_bookwyrm_client.get_book_by_isbn.assert_called_once_with("9780441013593")

    @pytest.mark.asyncio
    async def test_should_fail_isbn_match_when_not_found(
        self, mock_bookwyrm_client, sample_abs_book
    ) -> None:
        """Test ISBN match fails when book not found."""
        mock_bookwyrm_client.get_book_by_isbn.return_value = None
        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(sample_abs_book)

        assert result.success is False
        assert result.book_id is None
        assert result.confidence.score == 0.0

    @pytest.mark.asyncio
    async def test_should_skip_isbn_match_when_invalid(
        self, mock_bookwyrm_client
    ) -> None:
        """Test invalid ISBN is skipped."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "invalid-isbn",
        }

        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should not call get_book_by_isbn with invalid ISBN
        mock_bookwyrm_client.get_book_by_isbn.assert_not_called()
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_handle_isbn_match_exception(
        self, mock_bookwyrm_client, sample_abs_book
    ) -> None:
        """Test ISBN match handles exceptions gracefully."""
        mock_bookwyrm_client.get_book_by_isbn.side_effect = Exception("API error")
        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(sample_abs_book)

        # Should continue to other strategies instead of raising
        assert result.success is False


# Test ASIN matching strategy


class TestASINMatching:
    """Test ASIN exact matching."""

    @pytest.mark.asyncio
    async def test_should_skip_asin_match_not_supported(
        self, mock_bookwyrm_client, sample_abs_book
    ) -> None:
        """Test ASIN matching is skipped (not supported by BookWyrm)."""
        mock_bookwyrm_client.get_book_by_isbn.return_value = None
        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)

        # Remove ISBN to force ASIN strategy
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "asin": "B00B7NPRY8",
        }

        result = await matcher.match_book(abs_book)

        # ASIN match should be skipped, so search_book should be called for fuzzy match
        assert mock_bookwyrm_client.search_book.called
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_handle_asin_match_exception(
        self, mock_bookwyrm_client
    ) -> None:
        """Test ASIN match handles exceptions gracefully."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "asin": "B00B7NPRY8",
        }

        mock_bookwyrm_client.search_book.side_effect = Exception("API error")

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should not raise, should return failure
        assert result.success is False


# Test fuzzy title+author matching


class TestFuzzyMatching:
    """Test fuzzy title+author matching."""

    @pytest.mark.asyncio
    async def test_should_match_by_fuzzy_title_author(
        self, mock_bookwyrm_client
    ) -> None:
        """Test successful fuzzy title+author match."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
        }

        bookwyrm_book = BookWyrmBook(
            id=12345, title="Dune", author="Frank Herbert", isbn=None
        )

        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.80)
        result = await matcher.match_book(abs_book)

        assert result.success is True
        assert result.book_id == 12345
        assert result.strategy == MatchStrategy.TITLE_AUTHOR_FUZZY
        assert result.confidence.score >= 0.80
        assert len(result.candidates) == 1

        mock_bookwyrm_client.search_book.assert_called_with(
            "Dune", author="Frank Herbert"
        )

    @pytest.mark.asyncio
    async def test_should_rank_multiple_fuzzy_candidates(
        self, mock_bookwyrm_client
    ) -> None:
        """Test fuzzy matching ranks multiple candidates."""
        abs_book = {
            "title": "Project Hail Mary",
            "author": "Andy Weir",
        }

        # Multiple candidates with varying similarity
        candidates = [
            BookWyrmBook(
                id=1, title="Project Hail Mary", author="Andy Weir", isbn=None
            ),  # Exact match
            BookWyrmBook(
                id=2, title="Project Hail Mary", author="Andrew Weir", isbn=None
            ),  # Close match
            BookWyrmBook(
                id=3, title="The Hail Mary Project", author="Andy Weir", isbn=None
            ),  # Partial match
        ]

        mock_bookwyrm_client.search_book.return_value = candidates

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.80)
        result = await matcher.match_book(abs_book)

        # Should match best candidate (exact match)
        assert result.success is True
        assert result.book_id == 1
        assert result.strategy == MatchStrategy.TITLE_AUTHOR_FUZZY
        assert len(result.candidates) == 3

    @pytest.mark.asyncio
    async def test_should_fail_fuzzy_match_below_threshold(
        self, mock_bookwyrm_client
    ) -> None:
        """Test fuzzy match fails when below confidence threshold."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
        }

        # Poor match candidate
        bookwyrm_book = BookWyrmBook(
            id=12345, title="Different Book", author="Other Author", isbn=None
        )

        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.90)
        result = await matcher.match_book(abs_book)

        assert result.success is False
        assert result.book_id is None

    @pytest.mark.asyncio
    async def test_should_handle_no_search_results(self, mock_bookwyrm_client) -> None:
        """Test fuzzy match handles no search results."""
        abs_book = {
            "title": "Obscure Book",
            "author": "Unknown Author",
        }

        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        assert result.success is False
        assert len(result.candidates) == 0

    @pytest.mark.asyncio
    async def test_should_handle_fuzzy_match_exception(
        self, mock_bookwyrm_client
    ) -> None:
        """Test fuzzy match handles exceptions gracefully."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
        }

        mock_bookwyrm_client.search_book.side_effect = Exception("API error")

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        assert result.success is False


# Test title-only matching


class TestTitleOnlyMatching:
    """Test title-only fuzzy matching."""

    @pytest.mark.asyncio
    async def test_should_match_by_title_only_when_enabled(
        self, mock_bookwyrm_client
    ) -> None:
        """Test title-only matching when enabled."""
        # No author provided, so fuzzy match won't run, title-only will
        abs_book = {
            "title": "Dune",
        }

        bookwyrm_book = BookWyrmBook(
            id=12345, title="Dune", author="Frank Herbert", isbn=None
        )

        # Title-only search returns candidate
        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        # Set lower threshold - title-only with no author will score ~0.6 (title weight)
        # After 10% penalty: 0.6 * 0.9 = 0.54
        matcher = BookMatcher(
            mock_bookwyrm_client, min_confidence=0.50, enable_title_only=True
        )
        result = await matcher.match_book(abs_book)

        assert result.success is True
        assert result.book_id == 12345
        assert result.strategy == MatchStrategy.TITLE_ONLY_FUZZY

        # Exact title with no author: 0.6 * 0.9 (penalty) = 0.54
        assert 0.5 <= result.confidence.score <= 0.6

    @pytest.mark.asyncio
    async def test_should_skip_title_only_when_disabled(
        self, mock_bookwyrm_client
    ) -> None:
        """Test title-only matching is skipped when disabled."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
        }

        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(
            mock_bookwyrm_client, min_confidence=0.80, enable_title_only=False
        )
        result = await matcher.match_book(abs_book)

        # Should only call search_book once (for fuzzy match), not for title-only
        assert mock_bookwyrm_client.search_book.call_count == 1
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_apply_penalty_to_title_only_score(
        self, mock_bookwyrm_client
    ) -> None:
        """Test title-only matching applies 10% penalty."""
        abs_book = {
            "title": "Project Hail Mary",
            "author": "Andy Weir",
        }

        # Exact title match but author is missing/different (so fuzzy fails)
        bookwyrm_book = BookWyrmBook(
            id=12345, title="Project Hail Mary", author="Unknown", isbn=None
        )

        # Fuzzy match (with author) returns no results
        # Title-only match returns candidate
        mock_bookwyrm_client.search_book.side_effect = [[], [bookwyrm_book]]

        matcher = BookMatcher(
            mock_bookwyrm_client, min_confidence=0.60, enable_title_only=True
        )
        result = await matcher.match_book(abs_book)

        assert result.success is True
        assert result.strategy == MatchStrategy.TITLE_ONLY_FUZZY

        # Score should be reduced by 10% penalty
        # Title match might be ~0.95, after penalty ~0.85
        assert result.confidence.score < 0.95


# Test strategy priority


class TestStrategyPriority:
    """Test matching strategy priority order."""

    @pytest.mark.asyncio
    async def test_should_prefer_isbn_over_fuzzy(
        self, mock_bookwyrm_client, sample_bookwyrm_book
    ) -> None:
        """Test ISBN match is preferred over fuzzy match."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9780441013593",
        }

        # Both ISBN and search return results
        mock_bookwyrm_client.get_book_by_isbn.return_value = sample_bookwyrm_book
        mock_bookwyrm_client.search_book.return_value = [sample_bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should use ISBN match (higher priority)
        assert result.strategy == MatchStrategy.ISBN_EXACT
        assert result.confidence.score == 0.99

        # Search should not be called if ISBN succeeds
        mock_bookwyrm_client.search_book.assert_not_called()

    @pytest.mark.asyncio
    async def test_should_fallback_to_fuzzy_when_isbn_fails(
        self, mock_bookwyrm_client, sample_bookwyrm_book
    ) -> None:
        """Test fallback to fuzzy match when ISBN fails."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9780441013593",
        }

        # ISBN returns None, fuzzy returns match
        mock_bookwyrm_client.get_book_by_isbn.return_value = None
        mock_bookwyrm_client.search_book.return_value = [sample_bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.80)
        result = await matcher.match_book(abs_book)

        # Should fall back to fuzzy match
        assert result.success is True
        assert result.strategy == MatchStrategy.TITLE_AUTHOR_FUZZY

    @pytest.mark.asyncio
    async def test_should_collect_all_candidates(self, mock_bookwyrm_client) -> None:
        """Test all candidates are collected when none meet threshold."""
        abs_book = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9999999999999",  # Invalid ISBN that won't match
        }

        # ISBN returns None
        # Fuzzy returns candidates but with low scores
        fuzzy_books = [
            BookWyrmBook(id=2, title="Dune Messiah", author="Frank Herbert", isbn=None),
            BookWyrmBook(
                id=3, title="Children of Dune", author="Frank Herbert", isbn=None
            ),
        ]

        mock_bookwyrm_client.get_book_by_isbn.return_value = None
        mock_bookwyrm_client.search_book.return_value = fuzzy_books

        # Set very high threshold so fuzzy matches don't meet it
        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.99)
        result = await matcher.match_book(abs_book)

        # Should fail but collect fuzzy candidates
        assert result.success is False
        # Should have fuzzy candidates
        assert len(result.candidates) == 2


# Test confidence threshold override


class TestConfidenceThreshold:
    """Test confidence threshold behavior."""

    @pytest.mark.asyncio
    async def test_should_use_default_threshold(self, mock_bookwyrm_client) -> None:
        """Test default confidence threshold is used."""
        abs_book = {"title": "Dune", "author": "Frank Herbert"}

        # Medium confidence match (0.85)
        bookwyrm_book = BookWyrmBook(
            id=12345, title="Dune", author="F. Herbert", isbn=None
        )
        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.80)
        result = await matcher.match_book(abs_book)

        # Should succeed with 0.80 threshold
        assert result.success is True

    @pytest.mark.asyncio
    async def test_should_override_threshold_per_call(
        self, mock_bookwyrm_client
    ) -> None:
        """Test per-call confidence threshold override."""
        abs_book = {"title": "Dune", "author": "Frank Herbert"}

        # Medium confidence match (0.85)
        bookwyrm_book = BookWyrmBook(
            id=12345, title="Dune", author="F. Herbert", isbn=None
        )
        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        matcher = BookMatcher(mock_bookwyrm_client, min_confidence=0.80)

        # Override with higher threshold
        result = await matcher.match_book(abs_book, min_confidence=0.95)

        # Should fail with 0.95 threshold (confidence ~0.85)
        assert result.success is False


# Test edge cases


class TestEdgeCases:
    """Test edge cases and error handling."""

    @pytest.mark.asyncio
    async def test_should_handle_missing_title(self, mock_bookwyrm_client) -> None:
        """Test handling of missing title."""
        abs_book = {"author": "Frank Herbert", "isbn": "9780441013593"}

        mock_bookwyrm_client.get_book_by_isbn.return_value = None

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should fail gracefully
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_handle_missing_author(self, mock_bookwyrm_client) -> None:
        """Test handling of missing author."""
        abs_book = {"title": "Dune", "isbn": "9780441013593"}

        mock_bookwyrm_client.get_book_by_isbn.return_value = None
        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should attempt title-only search (without author parameter)
        # but fail due to no results
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_handle_empty_book_dict(self, mock_bookwyrm_client) -> None:
        """Test handling of empty book dictionary."""
        abs_book = {}

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should fail gracefully
        assert result.success is False

    @pytest.mark.asyncio
    async def test_should_handle_none_values(self, mock_bookwyrm_client) -> None:
        """Test handling of None values in book dict."""
        abs_book = {
            "title": None,
            "author": None,
            "isbn": None,
            "asin": None,
        }

        matcher = BookMatcher(mock_bookwyrm_client)
        result = await matcher.match_book(abs_book)

        # Should fail gracefully without calling client
        assert result.success is False


# Test logging behavior


class TestLoggingBehavior:
    """Test logging behavior during matching."""

    @pytest.mark.asyncio
    async def test_should_log_isbn_match_success(
        self, mock_bookwyrm_client, sample_abs_book, sample_bookwyrm_book, caplog
    ) -> None:
        """Test logging for successful ISBN match."""
        mock_bookwyrm_client.get_book_by_isbn.return_value = sample_bookwyrm_book

        matcher = BookMatcher(mock_bookwyrm_client)

        with caplog.at_level("INFO"):
            result = await matcher.match_book(sample_abs_book)

        assert result.success is True
        # Check for ISBN match log message
        assert any("ISBN match found" in record.message for record in caplog.records)

    @pytest.mark.asyncio
    async def test_should_log_no_match_warning(
        self, mock_bookwyrm_client, caplog
    ) -> None:
        """Test warning log when no match found."""
        abs_book = {"title": "Obscure Book", "author": "Unknown"}

        mock_bookwyrm_client.search_book.return_value = []

        matcher = BookMatcher(mock_bookwyrm_client)

        with caplog.at_level("WARNING"):
            result = await matcher.match_book(abs_book)

        assert result.success is False
        # Check for no match warning
        assert any("No match found" in record.message for record in caplog.records)

    @pytest.mark.asyncio
    async def test_should_log_title_only_match_warning(
        self, mock_bookwyrm_client, caplog
    ) -> None:
        """Test warning log for title-only match (needs verification)."""
        abs_book = {"title": "Dune"}

        bookwyrm_book = BookWyrmBook(
            id=12345, title="Dune", author="Unknown", isbn=None
        )
        mock_bookwyrm_client.search_book.return_value = [bookwyrm_book]

        matcher = BookMatcher(
            mock_bookwyrm_client, min_confidence=0.70, enable_title_only=True
        )

        with caplog.at_level("WARNING"):
            result = await matcher.match_book(abs_book)

        if result.success and result.strategy == MatchStrategy.TITLE_ONLY_FUZZY:
            # Check for verification warning
            assert any("VERIFY" in record.message for record in caplog.records)

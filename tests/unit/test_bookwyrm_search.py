"""
Unit tests for BookWyrmSearchService.

Tests BookWyrm search with confidence scoring.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.services.bookwyrm_search import BookWyrmSearchService

# Test fixtures


@pytest.fixture
def mock_bookwyrm_client():
    """Create mock BookWyrmClient."""
    client = MagicMock(spec=BookWyrmClient)
    client.get_book_by_isbn = AsyncMock()
    client.search_book = AsyncMock()
    return client


@pytest.fixture
def sample_bookwyrm_books():
    """Sample BookWyrm book results."""
    return [
        BookWyrmBook(
            id=12345,
            title="Dune",
            author="Frank Herbert",
            isbn="9780441013593",
            cover_url="https://example.com/dune.jpg",
        ),
        BookWyrmBook(
            id=12346,
            title="Dune Messiah",
            author="Frank Herbert",
            isbn="9780441172696",
            cover_url="https://example.com/dune2.jpg",
        ),
        BookWyrmBook(
            id=54321,
            title="The Dune Encyclopedia",
            author="Willis E. McNelly",
            isbn=None,
            cover_url=None,
        ),
    ]


# Tests


@pytest.mark.asyncio
async def test_search_with_confidence_isbn_exact_match(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test search with exact ISBN match."""
    mock_bookwyrm_client.get_book_by_isbn.return_value = sample_bookwyrm_books[0]

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Dune", author="Frank Herbert", isbn="9780441013593"
    )

    assert len(results) == 1
    assert results[0]["id"] == "12345"
    assert results[0]["title"] == "Dune"
    assert results[0]["author"] == "Frank Herbert"
    assert results[0]["isbn"] == "9780441013593"
    assert results[0]["confidence"] == 0.99  # Very high for ISBN match


@pytest.mark.asyncio
async def test_search_with_confidence_isbn_not_found(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test search falls back to text search when ISBN not found."""
    mock_bookwyrm_client.get_book_by_isbn.return_value = None
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Dune", author="Frank Herbert", isbn="9999999999999"
    )

    # Should fall back to text search
    assert len(results) > 0
    mock_bookwyrm_client.search_book.assert_called_once()


@pytest.mark.asyncio
async def test_search_with_confidence_text_search(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test text-based search with confidence scoring."""
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Dune", author="Frank Herbert", isbn=None
    )

    assert len(results) == 3
    # Results should be sorted by confidence (highest first)
    assert results[0]["confidence"] >= results[1]["confidence"]
    assert results[1]["confidence"] >= results[2]["confidence"]


@pytest.mark.asyncio
async def test_search_with_confidence_no_results(mock_bookwyrm_client):
    """Test search with no results."""
    mock_bookwyrm_client.search_book.return_value = []

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Nonexistent Book", author="Unknown Author"
    )

    assert len(results) == 0


@pytest.mark.asyncio
async def test_search_with_confidence_no_author(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test search without author provided."""
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author=None)

    assert len(results) == 3
    # Should still return results with reasonable confidence
    assert all(r["confidence"] > 0.0 for r in results)


@pytest.mark.asyncio
async def test_search_with_confidence_top_10_limit(mock_bookwyrm_client):
    """Test that results are limited to top 10."""
    # Create 20 results
    many_books = [
        BookWyrmBook(
            id=10000 + i,
            title=f"Book {i}",
            author="Author Name",
            isbn=None,
            cover_url=None,
        )
        for i in range(20)
    ]

    mock_bookwyrm_client.search_book.return_value = many_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Book", author="Author Name")

    # Should limit to top 10
    assert len(results) == 10


@pytest.mark.asyncio
async def test_search_with_confidence_isbn_boost(mock_bookwyrm_client):
    """Test that results with ISBN get confidence boost."""
    books_with_without_isbn = [
        BookWyrmBook(
            id=1,
            title="Exact Match No ISBN",
            author="Author Name",
            isbn=None,
            cover_url=None,
        ),
        BookWyrmBook(
            id=2,
            title="Exact Match With ISBN",
            author="Author Name",
            isbn="9780123456789",
            cover_url=None,
        ),
    ]

    mock_bookwyrm_client.search_book.return_value = books_with_without_isbn

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Exact Match", author="Author Name"
    )

    # Book with ISBN should have higher confidence
    book_with_isbn = next(r for r in results if r["id"] == "2")
    book_without_isbn = next(r for r in results if r["id"] == "1")

    assert book_with_isbn["confidence"] > book_without_isbn["confidence"]


@pytest.mark.asyncio
async def test_search_with_confidence_handles_search_error(mock_bookwyrm_client):
    """Test handling of search errors."""
    mock_bookwyrm_client.search_book.side_effect = Exception("API Error")

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author="Frank Herbert")

    # Should return empty list on error
    assert len(results) == 0


@pytest.mark.asyncio
async def test_search_with_confidence_handles_isbn_lookup_error(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test that search continues if ISBN lookup fails."""
    mock_bookwyrm_client.get_book_by_isbn.side_effect = Exception("ISBN API Error")
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="Dune", author="Frank Herbert", isbn="9780441013593"
    )

    # Should fall back to text search
    assert len(results) > 0
    mock_bookwyrm_client.search_book.assert_called_once()


@pytest.mark.asyncio
async def test_search_with_confidence_partial_title_match(mock_bookwyrm_client):
    """Test confidence scoring for partial title matches."""
    books = [
        BookWyrmBook(
            id=1,
            title="The Complete Book of Dune",
            author="Frank Herbert",
            isbn=None,
            cover_url=None,
        ),
        BookWyrmBook(
            id=2,
            title="Dune",  # Exact match
            author="Frank Herbert",
            isbn=None,
            cover_url=None,
        ),
    ]

    mock_bookwyrm_client.search_book.return_value = books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author="Frank Herbert")

    # Exact title match should have higher confidence
    exact_match = next(r for r in results if r["title"] == "Dune")
    partial_match = next(
        r for r in results if r["title"] == "The Complete Book of Dune"
    )

    assert exact_match["confidence"] > partial_match["confidence"]


@pytest.mark.asyncio
async def test_search_with_confidence_author_variations(mock_bookwyrm_client):
    """Test confidence scoring with author name variations."""
    books = [
        BookWyrmBook(
            id=1,
            title="Dune",
            author="Frank Herbert",  # Exact match
            isbn=None,
            cover_url=None,
        ),
        BookWyrmBook(
            id=2,
            title="Dune",
            author="Frank P. Herbert",  # With middle initial
            isbn=None,
            cover_url=None,
        ),
        BookWyrmBook(
            id=3,
            title="Dune",
            author="Herbert, Frank",  # Last name first
            isbn=None,
            cover_url=None,
        ),
    ]

    mock_bookwyrm_client.search_book.return_value = books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author="Frank Herbert")

    # All should have relatively high confidence
    assert all(r["confidence"] > 0.7 for r in results)


@pytest.mark.asyncio
async def test_search_with_confidence_unicode_characters(mock_bookwyrm_client):
    """Test search with unicode characters in title/author."""
    books = [
        BookWyrmBook(
            id=1,
            title="日本語のタイトル",
            author="François Müller",
            isbn=None,
            cover_url=None,
        )
    ]

    mock_bookwyrm_client.search_book.return_value = books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(
        title="日本語のタイトル", author="François Müller"
    )

    assert len(results) == 1
    assert results[0]["title"] == "日本語のタイトル"
    assert results[0]["author"] == "François Müller"


@pytest.mark.asyncio
async def test_search_with_confidence_isbn_normalization(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test that ISBN is normalized for matching."""
    book_with_isbn = sample_bookwyrm_books[0]
    mock_bookwyrm_client.get_book_by_isbn.return_value = book_with_isbn

    service = BookWyrmSearchService(mock_bookwyrm_client)

    # Search with ISBN-10 format
    results = await service.search_with_confidence(
        title="Dune", author="Frank Herbert", isbn="0441013597"  # ISBN-10
    )

    # Should still find match (ISBN normalization happens in confidence calculation)
    assert len(results) > 0


@pytest.mark.asyncio
async def test_search_with_confidence_empty_title(mock_bookwyrm_client):
    """Test search with empty title."""
    mock_bookwyrm_client.search_book.return_value = []

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="", author="Author")

    # Should handle gracefully
    assert len(results) == 0


@pytest.mark.asyncio
async def test_search_with_confidence_logs_correctly(
    mock_bookwyrm_client, sample_bookwyrm_books, caplog
):
    """Test that appropriate log messages are generated."""
    import logging

    caplog.set_level(logging.INFO)

    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    await service.search_with_confidence(title="Dune", author="Frank Herbert")

    assert "Searching BookWyrm for" in caplog.text
    assert "Returning" in caplog.text


@pytest.mark.asyncio
async def test_calculate_confidence_title_author_weights(mock_bookwyrm_client):
    """Test that confidence calculation properly weights title and author."""
    service = BookWyrmSearchService(mock_bookwyrm_client)

    # Perfect title match, poor author match
    conf1 = service._calculate_confidence(
        query_title="Dune",
        query_author="Frank Herbert",
        query_isbn=None,
        result_title="Dune",
        result_author="Different Author",
        result_isbn=None,
    )

    # Poor title match, perfect author match
    conf2 = service._calculate_confidence(
        query_title="Dune",
        query_author="Frank Herbert",
        query_isbn=None,
        result_title="Different Title",
        result_author="Frank Herbert",
        result_isbn=None,
    )

    # Title is weighted 60%, author 40%, so title match should score higher
    assert conf1 > conf2


@pytest.mark.asyncio
async def test_search_with_confidence_result_structure(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test that result structure matches expected schema."""
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author="Frank Herbert")

    # Verify result structure
    for result in results:
        assert "id" in result
        assert "title" in result
        assert "author" in result
        assert "year" in result
        assert "isbn" in result
        assert "confidence" in result

        # Verify types
        assert isinstance(result["id"], str)
        assert isinstance(result["title"], str)
        assert isinstance(result["author"], str)
        assert result["year"] is None  # BookWyrmBook doesn't have year
        assert isinstance(result["confidence"], float)


@pytest.mark.asyncio
async def test_search_with_confidence_confidence_range(
    mock_bookwyrm_client, sample_bookwyrm_books
):
    """Test that confidence scores are in valid range (0.0-1.0)."""
    mock_bookwyrm_client.search_book.return_value = sample_bookwyrm_books

    service = BookWyrmSearchService(mock_bookwyrm_client)
    results = await service.search_with_confidence(title="Dune", author="Frank Herbert")

    # All confidence scores should be between 0 and 1
    for result in results:
        assert 0.0 <= result["confidence"] <= 1.0

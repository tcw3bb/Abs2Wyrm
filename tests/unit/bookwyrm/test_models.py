"""Tests for BookWyrm data models."""

import pytest

from src.bookwyrm.models import BookWyrmBook, BookWyrmEdition, SearchResult


class TestBookWyrmBook:
    """Test BookWyrmBook model."""

    def test_book_creation(self):
        """Test creating a BookWyrmBook instance."""
        book = BookWyrmBook(
            id=123,
            title="Test Book",
            author="Test Author",
            cover_url="https://example.com/cover.jpg",
            isbn="9781234567890",
        )

        assert book.id == 123
        assert book.title == "Test Book"
        assert book.author == "Test Author"
        assert book.cover_url == "https://example.com/cover.jpg"
        assert book.isbn == "9781234567890"

    def test_book_optional_fields(self):
        """Test BookWyrmBook with optional fields missing."""
        book = BookWyrmBook(
            id=123,
            title="Test Book",
            author="Test Author",
        )

        assert book.cover_url is None
        assert book.isbn is None

    def test_book_repr(self):
        """Test BookWyrmBook __repr__ method."""
        book = BookWyrmBook(
            id=123,
            title="Test Book",
            author="Test Author",
        )

        repr_str = repr(book)
        assert "BookWyrmBook" in repr_str
        assert "id=123" in repr_str
        assert "Test Book" in repr_str
        assert "Test Author" in repr_str

    def test_book_validation(self):
        """Test Pydantic validation."""
        # Missing required fields
        with pytest.raises(ValueError):
            BookWyrmBook(title="Test Book")


class TestBookWyrmEdition:
    """Test BookWyrmEdition model."""

    def test_edition_creation(self):
        """Test creating a BookWyrmEdition instance."""
        edition = BookWyrmEdition(
            id=456,
            title="Test Edition",
            author="Test Author",
            cover_url="https://example.com/cover.jpg",
            isbn="9781234567890",
            work_id=123,
            publisher="Test Publisher",
            publication_year=2024,
        )

        assert edition.id == 456
        assert edition.title == "Test Edition"
        assert edition.author == "Test Author"
        assert edition.cover_url == "https://example.com/cover.jpg"
        assert edition.isbn == "9781234567890"
        assert edition.work_id == 123
        assert edition.publisher == "Test Publisher"
        assert edition.publication_year == 2024

    def test_edition_optional_fields(self):
        """Test BookWyrmEdition with optional fields missing."""
        edition = BookWyrmEdition(
            id=456,
            title="Test Edition",
            author="Test Author",
        )

        assert edition.cover_url is None
        assert edition.isbn is None
        assert edition.work_id is None
        assert edition.publisher is None
        assert edition.publication_year is None

    def test_edition_repr(self):
        """Test BookWyrmEdition __repr__ method."""
        edition = BookWyrmEdition(
            id=456,
            title="Test Edition",
            author="Test Author",
            isbn="9781234567890",
        )

        repr_str = repr(edition)
        assert "BookWyrmEdition" in repr_str
        assert "id=456" in repr_str
        assert "Test Edition" in repr_str
        assert "Test Author" in repr_str
        assert "9781234567890" in repr_str


class TestSearchResult:
    """Test SearchResult model."""

    def test_search_result_creation(self):
        """Test creating a SearchResult instance."""
        books = [
            BookWyrmBook(id=1, title="Book 1", author="Author 1"),
            BookWyrmBook(id=2, title="Book 2", author="Author 2"),
        ]

        result = SearchResult(books=books, total_results=2)

        assert len(result.books) == 2
        assert result.total_results == 2
        assert result.books[0].title == "Book 1"
        assert result.books[1].title == "Book 2"

    def test_search_result_empty(self):
        """Test creating empty SearchResult."""
        result = SearchResult()

        assert result.books == []
        assert result.total_results == 0

    def test_search_result_repr(self):
        """Test SearchResult __repr__ method."""
        books = [
            BookWyrmBook(id=1, title="Book 1", author="Author 1"),
            BookWyrmBook(id=2, title="Book 2", author="Author 2"),
        ]

        result = SearchResult(books=books, total_results=2)
        repr_str = repr(result)

        assert "SearchResult" in repr_str
        assert "total=2" in repr_str
        assert "books=2" in repr_str

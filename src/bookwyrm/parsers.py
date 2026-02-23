"""BookWyrm API response parsing utilities."""

import logging

from src.bookwyrm.models import BookWyrmBook

logger = logging.getLogger(__name__)


def extract_book_id(data: dict) -> int | None:
    """
    Extract book ID from various data formats.

    Args:
        data: Book data from API response.

    Returns:
        Book ID if found, None otherwise.
    """
    # Try direct ID field first
    if "id" in data:
        return data["id"]  # type: ignore[no-any-return]

    # Try extracting from key URL (e.g., "https://bookwyrm.social/book/12345")
    key = data.get("key", "")
    if key:
        parts = key.rstrip("/").split("/")
        if parts:
            try:
                return int(parts[-1])
            except ValueError:
                logger.warning(f"Could not extract book ID from key: {key}")

    return None


def extract_authors(data: dict) -> str:
    """
    Extract primary author name from various data formats.

    Args:
        data: Book data from API response.

    Returns:
        Primary author name, or "Unknown Author" if not found.
    """
    # Check for authors field (can be list, dict, or string)
    authors = data.get("authors", [])
    if authors:
        if isinstance(authors, list) and len(authors) > 0:
            author_obj = authors[0]
            if isinstance(author_obj, dict):
                return author_obj.get("name", "Unknown Author")  # type: ignore[no-any-return]
            return str(author_obj)
        if isinstance(authors, str):
            return authors

    # Check for author field (simple string format from array results)
    author = data.get("author")
    if author:
        return author  # type: ignore[no-any-return]

    return "Unknown Author"


def extract_isbn(data: dict) -> str | None:
    """
    Extract ISBN from book data (prefers ISBN-13 over ISBN-10).

    Args:
        data: Book data from API response.

    Returns:
        ISBN if found, None otherwise.
    """
    return data.get("isbn_13") or data.get("isbn_10") or data.get("isbn")


def extract_cover_url(data: dict) -> str | None:
    """
    Extract cover image URL from book data.

    Args:
        data: Book data from API response.

    Returns:
        Cover URL if found, None otherwise.
    """
    return data.get("cover") or data.get("cover_url")


def parse_book_data(data: dict, source: str = "details") -> BookWyrmBook | None:
    """
    Parse BookWyrm book data into standardized format.

    Handles multiple data formats from different API endpoints:
    - Search results (array format with "key" URL)
    - Search results (dict format with "results" array)
    - Book details (full book object)
    - ISBN lookup results

    Args:
        data: Raw book data from BookWyrm API.
        source: Source type ("search", "details", "isbn") for logging context.

    Returns:
        BookWyrmBook object if parsing successful, None otherwise.
    """
    try:
        # Extract book ID (required field)
        book_id = extract_book_id(data)
        if book_id is None:
            logger.warning(f"No book ID found in {source} data")
            return None

        # Extract required fields
        title = data.get("title", "Unknown Title")
        author = extract_authors(data)

        # Extract optional fields
        isbn = extract_isbn(data)
        cover_url = extract_cover_url(data)
        openlibrary_key = data.get("openlibrary_key")

        return BookWyrmBook(
            id=book_id,
            title=title,
            author=author,
            cover_url=cover_url,
            isbn=isbn,
            openlibrary_key=openlibrary_key,
        )

    except Exception as e:
        logger.warning(f"Failed to parse book from {source}: {e}")
        return None


def parse_search_results(data: dict) -> list[BookWyrmBook]:
    """
    Parse search results from JSON response (dict format).

    Args:
        data: JSON response data with "results" key.

    Returns:
        List of BookWyrmBook objects.
    """
    books = []
    results = data.get("results", [])

    for item in results:
        book = parse_book_data(item, source="search")
        if book:
            books.append(book)

    return books


def parse_search_results_array(data: list) -> list[BookWyrmBook]:
    """
    Parse search results from JSON array (actual BookWyrm format).

    Args:
        data: JSON array of search results.

    Returns:
        List of BookWyrmBook objects.
    """
    books = []

    for item in data:
        book = parse_book_data(item, source="search")
        if book:
            books.append(book)

    return books


def parse_book(data: dict) -> BookWyrmBook:
    """
    Parse book data from JSON response.

    Args:
        data: Book data from API response.

    Returns:
        BookWyrmBook object.

    Raises:
        ValueError: If required fields missing.
    """
    book = parse_book_data(data, source="details")
    if book is None:
        raise ValueError("Failed to parse book data: missing required fields")
    return book

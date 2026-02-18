"""
Book matching layer exceptions.

Custom exception classes for book matching operations including
match finding, ambiguity resolution, and book data validation.
"""


class MatchingError(Exception):
    """
    Base exception for all book matching errors.

    This is the parent class for all matching-related exceptions.
    Catch this to handle any matching error generically.

    When raised:
        Any error during book matching operations that doesn't fit
        a more specific exception type.

    What to do:
        - Log book details being matched
        - Fall back to manual matching flow
        - Return 400 or 500 depending on cause
        - Track failure rate for monitoring

    Example:
        >>> try:
        ...     match = await matcher.find_best_match(abs_book)
        ... except MatchingError as e:
        ...     logger.error(f"Matching failed for '{abs_book.title}': {e}")
        ...     return {"status": "manual_match_required"}
    """


class NoMatchFoundError(MatchingError):
    """
    No suitable book match found.

    Raised when matching algorithm cannot find any BookWyrm book
    that meets minimum confidence threshold for automatic matching.

    When raised:
        - No BookWyrm books found with matching ISBN
        - Title/author similarity below threshold
        - Search API returns empty results
        - Book exists in ABS but not in BookWyrm catalog

    What to do:
        - Return 404 or custom status to API caller
        - Prompt user for manual book selection
        - Log for improving matching algorithm
        - Consider lowering threshold or adding book to BookWyrm

    Example:
        >>> matches = await bookwyrm_client.search(title=abs_book.title)
        >>> if not matches:
        ...     raise NoMatchFoundError(
        ...         f"No BookWyrm books found matching '{abs_book.title}'"
        ...     )
        >>> # API response: {"status": "no_match", "manual_selection_required": true}
    """


class AmbiguousMatchError(MatchingError):
    """
    Multiple possible matches with similar confidence.

    Raised when matching algorithm finds multiple BookWyrm books
    with similar (high) confidence scores, making automatic
    selection ambiguous.

    When raised:
        - Multiple books with same ISBN (editions)
        - Similar titles/authors (series, reprints)
        - Confidence scores within ambiguity threshold (e.g., <5% difference)
        - Unable to disambiguate using metadata

    What to do:
        - Return matches to user for manual selection
        - Return 300 Multiple Choices or custom status
        - Log for improving disambiguation logic
        - Consider additional matching criteria

    Example:
        >>> top_matches = sorted(
        ...     matches, key=lambda m: m.confidence, reverse=True
        ... )
        >>> if (
        ...     len(top_matches) > 1
        ...     and top_matches[0].confidence - top_matches[1].confidence < 0.05
        ... ):
        ...     raise AmbiguousMatchError(
        ...         f"Found {len(top_matches)} similar matches for "
        ...         f"'{abs_book.title}': {[m.title for m in top_matches]}"
        ...     )
        >>> # API response: {"status": "ambiguous", "candidates": [...]}
    """


class InvalidBookDataError(MatchingError):
    """
    Book data invalid for matching.

    Raised when book metadata is missing, malformed, or insufficient
    for performing reliable matching operations.

    When raised:
        - Required fields missing (title, author)
        - Invalid ISBN format (wrong length, bad checksum)
        - Non-printable characters or encoding issues
        - Empty or whitespace-only fields
        - Metadata structure doesn't match expected schema

    What to do:
        - Return 400 Bad Request to API caller
        - Log for data quality monitoring
        - Attempt to normalize/clean data if possible
        - Request metadata update from source system

    Example:
        >>> if not abs_book.title or not abs_book.title.strip():
        ...     raise InvalidBookDataError(
        ...         f"Book title is empty for ABS book ID {abs_book.id}"
        ...     )
        >>> if abs_book.isbn and not is_valid_isbn(abs_book.isbn):
        ...     raise InvalidBookDataError(
        ...         f"Invalid ISBN format: '{abs_book.isbn}' "
        ...         f"for book '{abs_book.title}'"
        ...     )
        >>> # API response: 400 {"detail": "Book metadata is incomplete or invalid"}
    """

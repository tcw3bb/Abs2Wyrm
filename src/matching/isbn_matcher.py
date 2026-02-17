"""
ISBN matching strategy for book matching.

Handles exact ISBN-13/ISBN-10 matching with BookWyrm.
"""

import logging
from datetime import datetime
from typing import Optional

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.matching.confidence import create_isbn_confidence
from src.matching.normalizers import normalize_isbn

logger = logging.getLogger(__name__)


class IsbnMatcher:
    """
    Matches books by ISBN (exact match).

    Uses ISBN-13 as the canonical format (converts ISBN-10 automatically).
    ISBN matches are given very high confidence (0.99).
    """

    def __init__(self, bookwyrm_client: BookWyrmClient):
        """
        Initialize ISBN matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
        """
        self.client = bookwyrm_client

    async def try_match(
        self, isbn: str, title: str, author: str
    ) -> Optional[tuple[BookWyrmBook, object]]:
        """
        Try to match book by ISBN.

        Args:
            isbn: ISBN string (ISBN-10 or ISBN-13).
            title: Book title (for verification/logging).
            author: Author name (for verification/logging).

        Returns:
            Tuple of (BookWyrmBook, ConfidenceScore) if ISBN found, None otherwise.
        """
        try:
            # Normalize ISBN (converts ISBN-10 to ISBN-13, removes hyphens)
            normalized_isbn = normalize_isbn(isbn)
            if not normalized_isbn:
                logger.warning(f"Invalid ISBN: {isbn}")
                return None

            # Query BookWyrm by ISBN
            book = await self.client.get_book_by_isbn(normalized_isbn)

            if book:
                book_id = book.id
                book_title = book.title

                logger.debug(
                    f"ISBN match candidate: {book_id} - '{book_title}' (ISBN: {normalized_isbn})"
                )

                # Create high-confidence result
                confidence = create_isbn_confidence(normalized_isbn, book_id)

                return (book, confidence)

            logger.debug(f"No ISBN match found for: {normalized_isbn}")
            return None

        except Exception as e:
            logger.error(f"Error during ISBN match: {e}")
            return None

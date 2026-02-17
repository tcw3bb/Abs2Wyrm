"""
OpenLibrary ID matching strategy for book matching.

Handles exact OpenLibrary identifier matching with BookWyrm.
"""

import logging
from typing import Optional

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.matching.confidence import create_openlibrary_confidence

logger = logging.getLogger(__name__)


class OpenLibraryMatcher:
    """
    Matches books by OpenLibrary ID (exact match).

    OpenLibrary IDs come in different formats:
    - Works: OL123456W
    - Editions: OL123456M
    - Authors: OL123456A

    OpenLibrary matches are given very high confidence (0.97).
    """

    def __init__(self, bookwyrm_client: BookWyrmClient):
        """
        Initialize OpenLibrary ID matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
        """
        self.client = bookwyrm_client

    async def try_match(
        self, openlibrary_id: str, title: str, author: str
    ) -> Optional[tuple[BookWyrmBook, object]]:
        """
        Try to match book by OpenLibrary ID.

        Args:
            openlibrary_id: OpenLibrary identifier (e.g., OL123456M).
            title: Book title (for verification/logging).
            author: Author name (for verification/logging).

        Returns:
            Tuple of (BookWyrmBook, ConfidenceScore) if OpenLibrary ID found, None otherwise.
        """
        try:
            # Validate OpenLibrary ID format
            if not openlibrary_id or not openlibrary_id.startswith("OL"):
                logger.warning(f"Invalid OpenLibrary ID format: {openlibrary_id}")
                return None

            # Query BookWyrm by OpenLibrary ID
            book = await self.client.get_book_by_openlibrary_id(openlibrary_id)

            if book:
                book_id = book.id
                book_title = book.title

                logger.debug(
                    f"OpenLibrary ID match candidate: {book_id} - '{book_title}' (OpenLibrary: {openlibrary_id})"
                )

                # Create high-confidence result
                confidence = create_openlibrary_confidence(openlibrary_id, book_id)

                return (book, confidence)

            logger.debug(f"No OpenLibrary ID match found for: {openlibrary_id}")
            return None

        except Exception as e:
            logger.error(f"Error during OpenLibrary ID match: {e}")
            return None

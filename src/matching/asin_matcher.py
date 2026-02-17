"""
ASIN matching strategy for book matching.

Handles exact ASIN (Amazon Standard Identification Number) matching.
"""

import logging
from typing import Optional

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook

logger = logging.getLogger(__name__)


class AsinMatcher:
    """
    Matches books by ASIN (Amazon Standard Identification Number).

    Note: BookWyrm may not index ASIN, so this strategy may not be effective
    in practice. The BookWyrmBook model doesn't have an ASIN field.
    ASIN matches are given very high confidence (0.98).
    """

    def __init__(self, bookwyrm_client: BookWyrmClient):
        """
        Initialize ASIN matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
        """
        self.client = bookwyrm_client

    async def try_match(
        self, asin: str, title: str, author: str
    ) -> Optional[tuple[BookWyrmBook, object]]:
        """
        Try to match book by ASIN.

        Note: BookWyrm may not index ASIN, so this uses search.
        Since BookWyrmBook doesn't have an ASIN field, we can't verify ASIN.
        This strategy may not be effective without BookWyrm ASIN support.

        Args:
            asin: ASIN string.
            title: Book title (for verification).
            author: Author name (for verification).

        Returns:
            Tuple of (BookWyrmBook, ConfidenceScore) if ASIN found, None otherwise.
        """
        try:
            # Since BookWyrmBook doesn't have asin field, we can't verify ASIN
            # This strategy may not be effective without BookWyrm ASIN support
            # For now, skip ASIN matching
            logger.debug(
                "ASIN matching not fully supported "
                f"(BookWyrm doesn't index ASIN): {asin}"
            )
            return None

        except Exception as e:
            logger.error(f"Error during ASIN match: {e}")
            return None

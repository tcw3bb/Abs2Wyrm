"""
Fuzzy matching strategy for book matching.

Handles title/author similarity-based matching with confidence scoring.
"""

import logging

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.constants import TITLE_ONLY_PENALTY
from src.matching.confidence import ConfidenceScore, create_fuzzy_confidence
from src.matching.fuzzy_match import fuzzy_match_combined

logger = logging.getLogger(__name__)


class FuzzyMatcher:
    """
    Matches books by fuzzy title and author matching.

    Uses string similarity algorithms to match books when ISBN/ASIN
    are not available. Supports both title+author and title-only matching.
    """

    def __init__(
        self, bookwyrm_client: BookWyrmClient, enable_title_only: bool = False
    ):
        """
        Initialize fuzzy matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
            enable_title_only: Enable title-only fuzzy matching (default False).
        """
        self.client = bookwyrm_client
        self.enable_title_only = enable_title_only

    async def try_title_author_match(
        self, title: str, author: str, min_confidence: float
    ) -> tuple[BookWyrmBook, ConfidenceScore, list[BookWyrmBook]] | None:
        """
        Try to match book by fuzzy title+author matching.

        Args:
            title: Book title.
            author: Author name.
            min_confidence: Minimum confidence threshold.

        Returns:
            Tuple of (BookWyrmBook, ConfidenceScore, candidates) with best fuzzy match,
            None if no candidates.
        """
        try:
            # Search BookWyrm by title only - author is used for ranking/matching
            # NOTE: BookWyrm's search doesn't handle combined title+author queries well
            results = await self.client.search_book(title, author=author)

            if not results:
                logger.debug(f"No search results for: {title}")
                return None

            logger.debug(f"Found {len(results)} candidates for fuzzy matching")

            # Rank all candidates by fuzzy match score
            ranked = self._rank_candidates(title, author, results)

            if not ranked:
                return None

            # Get best match
            best_book, best_confidence = ranked[0]
            book_id = best_book.id
            book_title = best_book.title

            logger.debug(
                f"Best fuzzy match: {book_id} - '{book_title}' (confidence: {best_confidence.score})"
            )

            return (best_book, best_confidence, results)

        except Exception as e:
            logger.error(f"Error during fuzzy match: {e}")
            return None

    async def try_title_only_match(
        self, title: str, author: str, min_confidence: float
    ) -> tuple[BookWyrmBook, ConfidenceScore, list[BookWyrmBook]] | None:
        """
        Try to match book by title only (no author).

        WARNING: This can produce false positives for common titles.
        Applies a 10% confidence penalty to account for missing author verification.

        Args:
            title: Book title.
            author: Author name (for scoring, not search).
            min_confidence: Minimum confidence threshold.

        Returns:
            Tuple of (BookWyrmBook, ConfidenceScore, candidates) with best title match,
            None if no candidates.
        """
        try:
            # Search by title only
            results = await self.client.search_book(title)

            if not results:
                return None

            # Rank candidates (will have lower scores due to missing/wrong author)
            ranked = self._rank_candidates(title, author, results)

            if not ranked:
                return None

            # Get best match
            best_book, best_confidence = ranked[0]

            # Apply penalty for title-only matching
            # Reduce confidence by 10% to account for missing author verification
            penalized_score = max(best_confidence.score * TITLE_ONLY_PENALTY, 0.0)
            best_confidence.score = round(penalized_score, 3)

            return (best_book, best_confidence, results)

        except Exception as e:
            logger.error(f"Error during title-only match: {e}")
            return None

    def _rank_candidates(
        self, title: str, author: str, candidates: list[BookWyrmBook]
    ) -> list[tuple[BookWyrmBook, ConfidenceScore]]:
        """
        Rank candidates by fuzzy match confidence.

        Args:
            title: Audiobookshelf book title.
            author: Audiobookshelf book author.
            candidates: List of BookWyrmBook objects.

        Returns:
            List of (book, confidence) tuples, sorted by score (highest first).
        """
        scored: list[tuple[BookWyrmBook, ConfidenceScore]] = []

        for book in candidates:
            # Extract BookWyrm book metadata
            bw_title = book.title
            bw_author = book.author

            # Calculate fuzzy match score
            combined_score = fuzzy_match_combined(title, author, bw_title, bw_author)

            # Create confidence score
            confidence = create_fuzzy_confidence(
                title_score=combined_score,  # Use combined score for title
                author_score=combined_score,  # Use same score (already weighted)
                book_id=book.id,
                book_title=bw_title,
            )

            scored.append((book, confidence))

        # Sort by confidence score (highest first)
        scored.sort(key=lambda x: x[1].score, reverse=True)

        return scored

"""
Fuzzy matching strategy for book matching.

Handles title/author similarity-based matching with confidence scoring.
"""

import logging

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.matching.confidence import ConfidenceScore, create_fuzzy_confidence
from src.matching.fuzzy_match import fuzzy_match_combined

logger = logging.getLogger(__name__)


class FuzzyMatcher:
    """
    Matches books by fuzzy title and author matching.

    Uses string similarity algorithms to match books when ISBN/ASIN
    are not available. Supports both title+author and title-only matching.
    """

    def __init__(self, bookwyrm_client: BookWyrmClient):
        """
        Initialize fuzzy matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
        """
        self.client = bookwyrm_client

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
            # Search BookWyrm by title only first - author used for ranking
            results = await self.client.search_book(title, author=author)

            if not results:
                logger.debug(f"No search results for: {title}")
                return None

            logger.debug(f"Found {len(results)} candidates for fuzzy matching")

            # Rank all candidates by fuzzy match score
            ranked = self._rank_candidates(title, author, results)

            if ranked and ranked[0][1].score >= min_confidence:
                best_book, best_confidence = ranked[0]
                logger.debug(
                    f"Best fuzzy match: {best_book.id} - '{best_book.title}' (confidence: {best_confidence.score})"
                )
                return (best_book, best_confidence, results)

            # Title-only search didn't find a confident match.
            # Try "title author" combined query as a fallback — useful when a
            # common title (e.g. "Gateway") is dominated by the wrong author.
            if author:
                combined_query = f"{title} {author}"
                logger.debug(f"Trying combined title+author search: {combined_query!r}")
                combined_results = await self.client.search_book(combined_query)

                if combined_results:
                    # Merge with title-only results, deduplicating by book ID
                    seen_ids = {b.id for b in results}
                    new_results = [b for b in combined_results if b.id not in seen_ids]
                    all_results = results + new_results

                    ranked = self._rank_candidates(title, author, all_results)
                    if ranked:
                        best_book, best_confidence = ranked[0]
                        logger.debug(
                            f"Best fuzzy match (combined): {best_book.id} - '{best_book.title}' (confidence: {best_confidence.score})"
                        )
                        return (best_book, best_confidence, all_results)

            # Return best result from title-only search even if below threshold
            if ranked:
                best_book, best_confidence = ranked[0]
                return (best_book, best_confidence, results)

            return None

        except Exception as e:
            logger.error(f"Error during fuzzy match: {e}")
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

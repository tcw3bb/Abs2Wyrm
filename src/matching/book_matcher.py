"""
Book matching orchestrator for Audiobookshelf to BookWyrm sync.

Implements multi-strategy book matching with confidence scoring
to intelligently match books between the two systems.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.models import BookWyrmBook
from src.matching.confidence import (
    ConfidenceLevel,
    ConfidenceScore,
    create_asin_confidence,
    create_fuzzy_confidence,
    create_isbn_confidence,
)
from src.matching.fuzzy_match import fuzzy_match_combined
from src.matching.normalizers import normalize_isbn

logger = logging.getLogger(__name__)


class MatchStrategy(Enum):
    """
    Book matching strategies in priority order.
    """

    ISBN_EXACT = "isbn_exact"  # ISBN-13 exact match (highest priority)
    ASIN_EXACT = "asin_exact"  # ASIN exact match (second priority)
    TITLE_AUTHOR_FUZZY = "title_author_fuzzy"  # Fuzzy title+author match
    TITLE_ONLY_FUZZY = "title_only_fuzzy"  # Fuzzy title-only match (lowest priority)


@dataclass
class MatchResult:
    """
    Result of a book matching attempt.

    Attributes:
        success: Whether a match was found.
        book_id: BookWyrm book ID (None if no match).
        confidence: Confidence score for the match.
        strategy: Matching strategy that succeeded.
        candidates: List of all candidates considered.
        timestamp: When the match was attempted.
    """

    success: bool
    book_id: Optional[int]
    confidence: ConfidenceScore
    strategy: MatchStrategy
    candidates: list[BookWyrmBook]
    timestamp: datetime

    def is_auto_addable(self) -> bool:
        """
        Check if match is confident enough for auto-add.

        Returns:
            True if match should be automatically added.
        """
        return self.success and self.confidence.should_auto_add()

    def is_manual_review_needed(self) -> bool:
        """
        Check if manual review is needed.

        Returns:
            True if match needs manual review.
        """
        return self.success and self.confidence.should_suggest()

    def to_dict(self) -> dict[str, Any]:
        """
        Convert to dictionary for logging/storage.

        Returns:
            Dictionary representation.
        """
        return {
            "success": self.success,
            "book_id": self.book_id,
            "confidence": self.confidence.to_dict(),
            "strategy": self.strategy.value,
            "num_candidates": len(self.candidates),
            "timestamp": self.timestamp.isoformat(),
        }


class BookMatcher:
    """
    Matches Audiobookshelf books to BookWyrm books.

    Uses multiple strategies in priority order:
    1. ISBN exact match (confidence: 0.99)
    2. ASIN exact match (confidence: 0.98)
    3. Fuzzy title+author match (confidence: variable 0.0-0.95)
    4. Fuzzy title-only match (confidence: variable 0.0-0.85, if enabled)
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        min_confidence: float = 0.80,
        enable_title_only: bool = False,
    ):
        """
        Initialize book matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
            min_confidence: Minimum confidence threshold (default 0.80).
            enable_title_only: Enable title-only fuzzy matching (default False).
        """
        self.client = bookwyrm_client
        self.min_confidence = min_confidence
        self.enable_title_only = enable_title_only

    async def match_book(
        self, abs_book: dict[str, Any], min_confidence: Optional[float] = None
    ) -> MatchResult:
        """
        Match Audiobookshelf book to BookWyrm book.

        Tries strategies in order until a match meeting the confidence
        threshold is found.

        Args:
            abs_book: Audiobookshelf book dict with keys:
                - title: Book title (required)
                - author: Author name (optional)
                - isbn: ISBN (optional)
                - asin: ASIN (optional)
            min_confidence: Override default minimum confidence.

        Returns:
            MatchResult with best match (or failure if no match meets threshold).

        Examples:
            >>> matcher = BookMatcher(bookwyrm_client)
            >>> abs_book = {
            ...     "title": "Dune",
            ...     "author": "Frank Herbert",
            ...     "isbn": "9780441013593"
            ... }
            >>> result = await matcher.match_book(abs_book)
            >>> if result.is_auto_addable():
            ...     print(f"Auto-add book {result.book_id}")
        """
        threshold = min_confidence if min_confidence is not None else self.min_confidence

        # Extract book metadata
        title = abs_book.get("title", "")
        author = abs_book.get("author", "")
        isbn = abs_book.get("isbn", "")
        asin = abs_book.get("asin", "")

        logger.info(
            f"Matching book: '{title}' by '{author}' (ISBN: {isbn}, ASIN: {asin})"
        )

        all_candidates: list[BookWyrmBook] = []

        # Strategy 1: ISBN exact match
        if isbn:
            result = await self._try_isbn_match(isbn, title, author)
            if result and result.confidence.score >= threshold:
                logger.info(
                    f"ISBN match found: {result.book_id} (confidence: {result.confidence.score})"
                )
                return result
            if result:
                all_candidates.extend(result.candidates)

        # Strategy 2: ASIN exact match
        if asin:
            result = await self._try_asin_match(asin, title, author)
            if result and result.confidence.score >= threshold:
                logger.info(
                    f"ASIN match found: {result.book_id} (confidence: {result.confidence.score})"
                )
                return result
            if result:
                all_candidates.extend(result.candidates)

        # Strategy 3: Fuzzy title+author match
        if title and author:
            result = await self._try_fuzzy_match(title, author, threshold)
            if result and result.confidence.score >= threshold:
                logger.info(
                    f"Fuzzy match found: {result.book_id} (confidence: {result.confidence.score})"
                )
                return result
            if result:
                all_candidates.extend(result.candidates)

        # Strategy 4: Fuzzy title-only match (if enabled)
        if self.enable_title_only and title:
            result = await self._try_title_only_match(title, author, threshold)
            if result and result.confidence.score >= threshold:
                logger.warning(
                    f"Title-only match found: {result.book_id} (confidence: {result.confidence.score}) - VERIFY!"
                )
                return result
            if result:
                all_candidates.extend(result.candidates)

        # No match found meeting threshold
        logger.warning(
            f"No match found for '{title}' meeting threshold {threshold} ({len(all_candidates)} candidates considered)"
        )

        return MatchResult(
            success=False,
            book_id=None,
            confidence=ConfidenceScore(
                score=0.0,
                level=ConfidenceLevel.LOW,  # type: ignore
                strategy="none",
                details={"reason": "no_match", "threshold": threshold},
                action="skip",
            ),
            strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,  # Default
            candidates=all_candidates,
            timestamp=datetime.utcnow(),
        )

    async def _try_isbn_match(
        self, isbn: str, title: str, author: str
    ) -> Optional[MatchResult]:
        """
        Try to match book by ISBN.

        Args:
            isbn: ISBN string.
            title: Book title (for verification).
            author: Author name (for verification).

        Returns:
            MatchResult if ISBN found, None otherwise.
        """
        try:
            # Normalize ISBN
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

                return MatchResult(
                    success=True,
                    book_id=book_id,
                    confidence=confidence,
                    strategy=MatchStrategy.ISBN_EXACT,
                    candidates=[book],
                    timestamp=datetime.utcnow(),
                )

            logger.debug(f"No ISBN match found for: {normalized_isbn}")
            return None

        except Exception as e:
            logger.error(f"Error during ISBN match: {e}")
            return None

    async def _try_asin_match(
        self, asin: str, title: str, author: str
    ) -> Optional[MatchResult]:
        """
        Try to match book by ASIN.

        Note: BookWyrm may not index ASIN, so this uses search.

        Args:
            asin: ASIN string.
            title: Book title (for verification).
            author: Author name (for verification).

        Returns:
            MatchResult if ASIN found, None otherwise.
        """
        try:
            # Search for ASIN in BookWyrm
            # Note: BookWyrm may not index ASIN, so this uses search
            # and the BookWyrmBook model doesn't have ASIN field,
            # so ASIN matching may not work well in practice
            results = await self.client.search_book(asin)

            # Since BookWyrmBook doesn't have asin field, we can't verify ASIN
            # This strategy may not be effective without BookWyrm ASIN support
            # For now, skip ASIN matching
            logger.debug(
                f"ASIN matching not fully supported (BookWyrm doesn't index ASIN): {asin}"
            )
            return None

        except Exception as e:
            logger.error(f"Error during ASIN match: {e}")
            return None

    async def _try_fuzzy_match(
        self, title: str, author: str, min_confidence: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by fuzzy title+author matching.

        Args:
            title: Book title.
            author: Author name.
            min_confidence: Minimum confidence threshold.

        Returns:
            MatchResult with best fuzzy match, None if no candidates.
        """
        try:
            # Search BookWyrm by title and author
            search_query = f"{title} {author}"
            results = await self.client.search_book(title, author=author)

            if not results:
                logger.debug(f"No search results for: {search_query}")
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

            return MatchResult(
                success=True,
                book_id=book_id,
                confidence=best_confidence,
                strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
                candidates=results,
                timestamp=datetime.utcnow(),
            )

        except Exception as e:
            logger.error(f"Error during fuzzy match: {e}")
            return None

    async def _try_title_only_match(
        self, title: str, author: str, min_confidence: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by title only (no author).

        WARNING: This can produce false positives for common titles.

        Args:
            title: Book title.
            author: Author name (for scoring, not search).
            min_confidence: Minimum confidence threshold.

        Returns:
            MatchResult with best title match, None if no candidates.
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
            penalized_score = max(best_confidence.score * 0.9, 0.0)
            best_confidence.score = round(penalized_score, 3)

            return MatchResult(
                success=True,
                book_id=best_book.id,
                confidence=best_confidence,
                strategy=MatchStrategy.TITLE_ONLY_FUZZY,
                candidates=results,
                timestamp=datetime.utcnow(),
            )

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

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
from src.constants import CONFIDENCE_MANUAL_REVIEW_THRESHOLD
from src.matching.asin_matcher import AsinMatcher
from src.matching.confidence import ConfidenceLevel, ConfidenceScore
from src.matching.fuzzy_matcher import FuzzyMatcher
from src.matching.isbn_matcher import IsbnMatcher
from src.matching.openlibrary_matcher import OpenLibraryMatcher

logger = logging.getLogger(__name__)


class MatchStrategy(Enum):
    """
    Book matching strategies in priority order.
    """

    ISBN_EXACT = "isbn_exact"  # ISBN-13 exact match (highest priority)
    ASIN_EXACT = "asin_exact"  # ASIN exact match (second priority)
    OPENLIBRARY_EXACT = "openlibrary_exact"  # OpenLibrary ID exact match (third priority)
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
    3. OpenLibrary ID exact match (confidence: 0.97)
    4. Fuzzy title+author match (confidence: variable 0.0-0.95)
    5. Fuzzy title-only match (confidence: variable 0.0-0.85, if enabled)
    """

    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        min_confidence: float = CONFIDENCE_MANUAL_REVIEW_THRESHOLD,
        enable_title_only: bool = False,
    ):
        """
        Initialize book matcher.

        Args:
            bookwyrm_client: BookWyrm API client.
            min_confidence: Minimum confidence threshold (default CONFIDENCE_MANUAL_REVIEW_THRESHOLD).
            enable_title_only: Enable title-only fuzzy matching (default False).
        """
        self.client = bookwyrm_client
        self.min_confidence = min_confidence
        self.enable_title_only = enable_title_only

        # Initialize strategy matchers
        self.isbn_matcher = IsbnMatcher(bookwyrm_client)
        self.asin_matcher = AsinMatcher(bookwyrm_client)
        self.openlibrary_matcher = OpenLibraryMatcher(bookwyrm_client)
        self.fuzzy_matcher = FuzzyMatcher(bookwyrm_client, enable_title_only)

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
                - openlibrary_id: OpenLibrary ID (optional)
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
        threshold = (
            min_confidence if min_confidence is not None else self.min_confidence
        )

        # Extract book metadata
        title = abs_book.get("title", "")
        author = abs_book.get("author", "")
        isbn = abs_book.get("isbn", "")
        asin = abs_book.get("asin", "")
        openlibrary_id = abs_book.get("openlibrary_id", "")

        logger.info(
            f"Matching book: '{title}' by '{author}' (ISBN: {isbn}, ASIN: {asin}, OpenLibrary: {openlibrary_id})"
        )

        all_candidates: list[BookWyrmBook] = []

        # Strategy 1: ISBN exact match
        if isbn:
            result = await self._try_isbn_match(isbn, title, author, threshold)
            if result:
                if result.confidence.score >= threshold:
                    logger.info(
                        f"ISBN match found: {result.book_id} (confidence: {result.confidence.score})"
                    )
                    return result
                all_candidates.extend(result.candidates)

        # Strategy 2: ASIN exact match
        if asin:
            result = await self._try_asin_match(asin, title, author, threshold)
            if result:
                if result.confidence.score >= threshold:
                    logger.info(
                        f"ASIN match found: {result.book_id} (confidence: {result.confidence.score})"
                    )
                    return result
                all_candidates.extend(result.candidates)

        # Strategy 3: OpenLibrary ID exact match
        if openlibrary_id:
            result = await self._try_openlibrary_match(openlibrary_id, title, author, threshold)
            if result:
                if result.confidence.score >= threshold:
                    logger.info(
                        f"OpenLibrary ID match found: {result.book_id} (confidence: {result.confidence.score})"
                    )
                    return result
                all_candidates.extend(result.candidates)

        # Strategy 4: Fuzzy title+author match
        if title and author:
            result = await self._try_fuzzy_match(title, author, threshold)
            if result:
                if result.confidence.score >= threshold:
                    logger.info(
                        f"Fuzzy match found: {result.book_id} (confidence: {result.confidence.score})"
                    )
                    return result
                all_candidates.extend(result.candidates)

        # Strategy 5: Fuzzy title-only match (if enabled)
        if self.enable_title_only and title:
            result = await self._try_title_only_match(title, author, threshold)
            if result:
                if result.confidence.score >= threshold:
                    logger.warning(
                        f"Title-only match found: {result.book_id} (confidence: {result.confidence.score}) - VERIFY!"
                    )
                    return result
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
        self, isbn: str, title: str, author: str, threshold: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by ISBN using ISBN matcher strategy.

        Args:
            isbn: ISBN string.
            title: Book title (for verification).
            author: Author name (for verification).
            threshold: Minimum confidence threshold.

        Returns:
            MatchResult if ISBN found, None otherwise.
        """
        match_result = await self.isbn_matcher.try_match(isbn, title, author)

        if match_result:
            book, confidence = match_result
            return MatchResult(
                success=True,
                book_id=book.id,
                confidence=confidence,
                strategy=MatchStrategy.ISBN_EXACT,
                candidates=[book],
                timestamp=datetime.utcnow(),
            )

        return None

    async def _try_asin_match(
        self, asin: str, title: str, author: str, threshold: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by ASIN using ASIN matcher strategy.

        Args:
            asin: ASIN string.
            title: Book title (for verification).
            author: Author name (for verification).
            threshold: Minimum confidence threshold.

        Returns:
            MatchResult if ASIN found, None otherwise.
        """
        match_result = await self.asin_matcher.try_match(asin, title, author)

        if match_result:
            book, confidence = match_result
            return MatchResult(
                success=True,
                book_id=book.id,
                confidence=confidence,
                strategy=MatchStrategy.ASIN_EXACT,
                candidates=[book],
                timestamp=datetime.utcnow(),
            )

        return None

    async def _try_openlibrary_match(
        self, openlibrary_id: str, title: str, author: str, threshold: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by OpenLibrary ID using OpenLibrary matcher strategy.

        Args:
            openlibrary_id: OpenLibrary ID string (e.g., OL56973184M).
            title: Book title (for verification).
            author: Author name (for verification).
            threshold: Minimum confidence threshold.

        Returns:
            MatchResult if OpenLibrary ID found, None otherwise.
        """
        match_result = await self.openlibrary_matcher.try_match(openlibrary_id, title, author)

        if match_result:
            book, confidence = match_result
            return MatchResult(
                success=True,
                book_id=book.id,
                confidence=confidence,
                strategy=MatchStrategy.OPENLIBRARY_EXACT,
                candidates=[book],
                timestamp=datetime.utcnow(),
            )

        return None

    async def _try_fuzzy_match(
        self, title: str, author: str, threshold: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by fuzzy title+author matching.

        Args:
            title: Book title.
            author: Author name.
            threshold: Minimum confidence threshold.

        Returns:
            MatchResult with best fuzzy match, None if no candidates.
        """
        match_result = await self.fuzzy_matcher.try_title_author_match(
            title, author, threshold
        )

        if match_result:
            book, confidence, candidates = match_result
            return MatchResult(
                success=True,
                book_id=book.id,
                confidence=confidence,
                strategy=MatchStrategy.TITLE_AUTHOR_FUZZY,
                candidates=candidates,
                timestamp=datetime.utcnow(),
            )

        return None

    async def _try_title_only_match(
        self, title: str, author: str, threshold: float
    ) -> Optional[MatchResult]:
        """
        Try to match book by title only (no author).

        WARNING: This can produce false positives for common titles.

        Args:
            title: Book title.
            author: Author name (for scoring, not search).
            threshold: Minimum confidence threshold.

        Returns:
            MatchResult with best title match, None if no candidates.
        """
        match_result = await self.fuzzy_matcher.try_title_only_match(
            title, author, threshold
        )

        if match_result:
            book, confidence, candidates = match_result
            return MatchResult(
                success=True,
                book_id=book.id,
                confidence=confidence,
                strategy=MatchStrategy.TITLE_ONLY_FUZZY,
                candidates=candidates,
                timestamp=datetime.utcnow(),
            )

        return None

"""
Confidence scoring for book matching.

Provides confidence levels and scoring logic to determine whether
a book match should be auto-added, suggested for manual review, or skipped.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional


class ConfidenceLevel(Enum):
    """
    Confidence levels for book matching.

    Determines the recommended action based on match confidence.
    """

    VERY_HIGH = "very_high"  # 95%+ - Auto-add with high confidence
    HIGH = "high"  # 90-94% - Auto-add with logging
    MEDIUM = "medium"  # 80-89% - Suggest for manual review
    LOW = "low"  # <80% - Skip with warning


@dataclass
class ConfidenceScore:
    """
    Confidence score with reasoning and recommended action.

    Attributes:
        score: Confidence score (0.0-1.0).
        level: Confidence level enum.
        strategy: Matching strategy used (e.g., "isbn_exact", "fuzzy_title_author").
        details: Dictionary with match details (scores, matched fields, etc.).
        action: Recommended action ("auto_add", "suggest", "skip").
    """

    score: float
    level: ConfidenceLevel
    strategy: str
    details: dict[str, Any]
    action: str

    def should_auto_add(self) -> bool:
        """
        Check if match is confident enough for auto-add.

        Returns:
            True if confidence >= 90% (VERY_HIGH or HIGH).
        """
        return self.level in (ConfidenceLevel.VERY_HIGH, ConfidenceLevel.HIGH)

    def should_suggest(self) -> bool:
        """
        Check if match should be suggested for manual review.

        Returns:
            True if confidence is 80-89% (MEDIUM).
        """
        return self.level == ConfidenceLevel.MEDIUM

    def should_skip(self) -> bool:
        """
        Check if match should be skipped.

        Returns:
            True if confidence < 80% (LOW).
        """
        return self.level == ConfidenceLevel.LOW

    def to_dict(self) -> dict[str, Any]:
        """
        Convert to dictionary for logging/storage.

        Returns:
            Dictionary representation.
        """
        return {
            "score": self.score,
            "level": self.level.value,
            "strategy": self.strategy,
            "details": self.details,
            "action": self.action,
        }


def get_confidence_level(score: float) -> ConfidenceLevel:
    """
    Determine confidence level from score.

    Args:
        score: Confidence score (0.0-1.0).

    Returns:
        ConfidenceLevel enum.

    Examples:
        >>> get_confidence_level(0.96)
        ConfidenceLevel.VERY_HIGH
        >>> get_confidence_level(0.85)
        ConfidenceLevel.MEDIUM
    """
    if score >= 0.95:
        return ConfidenceLevel.VERY_HIGH
    elif score >= 0.90:
        return ConfidenceLevel.HIGH
    elif score >= 0.80:
        return ConfidenceLevel.MEDIUM
    else:
        return ConfidenceLevel.LOW


def get_action_for_confidence(score: float) -> str:
    """
    Determine recommended action based on confidence score.

    Args:
        score: Confidence score (0.0-1.0).

    Returns:
        Recommended action: "auto_add", "suggest", or "skip".

    Examples:
        >>> get_action_for_confidence(0.96)
        'auto_add'
        >>> get_action_for_confidence(0.85)
        'suggest'
        >>> get_action_for_confidence(0.50)
        'skip'
    """
    if score >= 0.90:
        return "auto_add"
    elif score >= 0.80:
        return "suggest"
    else:
        return "skip"


def calculate_confidence(
    match_scores: dict[str, float], strategy: str, details: Optional[dict] = None
) -> ConfidenceScore:
    """
    Calculate overall confidence from match scores.

    Args:
        match_scores: Dictionary with component scores:
            - title: Title match score (0.0-1.0)
            - author: Author match score (0.0-1.0)
            - isbn: ISBN match (1.0 if matched, 0.0 if not)
        strategy: Matching strategy used.
        details: Optional additional details to include.

    Returns:
        ConfidenceScore with level and recommended action.

    Examples:
        >>> scores = {"title": 0.95, "author": 0.90, "isbn": 0.0}
        >>> conf = calculate_confidence(scores, "fuzzy_title_author")
        >>> conf.should_auto_add()
        True
    """
    title_score = match_scores.get("title", 0.0)
    author_score = match_scores.get("author", 0.0)
    isbn_match = match_scores.get("isbn", 0.0)

    # Calculate weighted average (60% title, 40% author)
    base_score = (title_score * 0.6) + (author_score * 0.4)

    # ISBN match provides high confidence boost (capped at 0.99)
    if isbn_match > 0.5:
        base_score = min(max(base_score, 0.95) + 0.04, 0.99)

    final_score = round(base_score, 3)

    return ConfidenceScore(
        score=final_score,
        level=get_confidence_level(final_score),
        strategy=strategy,
        details={
            "title_score": title_score,
            "author_score": author_score,
            "isbn_match": isbn_match > 0.5,
            **(details or {}),
        },
        action=get_action_for_confidence(final_score),
    )


def _create_exact_match_confidence(
    score: float,
    strategy: str,
    identifier_key: str,
    identifier_value: str,
    book_id: int,
) -> ConfidenceScore:
    """
    Create confidence score for exact identifier match.

    Internal factory function for creating high-confidence exact matches.

    Args:
        score: Confidence score (0.0-1.0).
        strategy: Matching strategy name (e.g., "isbn_exact").
        identifier_key: Identifier type key (e.g., "isbn", "asin").
        identifier_value: Identifier value.
        book_id: BookWyrm book ID.

    Returns:
        ConfidenceScore with VERY_HIGH level.
    """
    return ConfidenceScore(
        score=score,
        level=ConfidenceLevel.VERY_HIGH,
        strategy=strategy,
        details={
            identifier_key: identifier_value,
            "book_id": book_id,
            "match_type": "exact",
        },
        action="auto_add",
    )


def create_isbn_confidence(isbn: str, book_id: int) -> ConfidenceScore:
    """
    Create confidence score for ISBN exact match.

    ISBN matches are given very high confidence (0.99).

    Args:
        isbn: Matched ISBN.
        book_id: BookWyrm book ID.

    Returns:
        ConfidenceScore with VERY_HIGH level.

    Examples:
        >>> conf = create_isbn_confidence("9780123456789", 12345)
        >>> conf.score
        0.99
        >>> conf.should_auto_add()
        True
    """
    return _create_exact_match_confidence(0.99, "isbn_exact", "isbn", isbn, book_id)


def create_asin_confidence(asin: str, book_id: int) -> ConfidenceScore:
    """
    Create confidence score for ASIN exact match.

    ASIN matches are given very high confidence (0.98).

    Args:
        asin: Matched ASIN.
        book_id: BookWyrm book ID.

    Returns:
        ConfidenceScore with VERY_HIGH level.

    Examples:
        >>> conf = create_asin_confidence("B08FHBV4ZX", 12345)
        >>> conf.score
        0.98
        >>> conf.should_auto_add()
        True
    """
    return _create_exact_match_confidence(0.98, "asin_exact", "asin", asin, book_id)


def create_openlibrary_confidence(openlibrary_id: str, book_id: int) -> ConfidenceScore:
    """
    Create confidence score for OpenLibrary ID exact match.

    OpenLibrary ID matches are given very high confidence (0.97).
    Slightly lower than ISBN (0.99) because OpenLibrary IDs can point
    to different editions of the same work.

    Args:
        openlibrary_id: Matched OpenLibrary ID.
        book_id: BookWyrm book ID.

    Returns:
        ConfidenceScore with VERY_HIGH level.

    Examples:
        >>> conf = create_openlibrary_confidence("OL123456M", 12345)
        >>> conf.score
        0.97
        >>> conf.should_auto_add()
        True
    """
    return _create_exact_match_confidence(
        0.97, "openlibrary_exact", "openlibrary_id", openlibrary_id, book_id
    )


def create_fuzzy_confidence(
    title_score: float, author_score: float, book_id: int, book_title: str
) -> ConfidenceScore:
    """
    Create confidence score for fuzzy match.

    Args:
        title_score: Title similarity (0.0-1.0).
        author_score: Author similarity (0.0-1.0).
        book_id: BookWyrm book ID.
        book_title: Matched book title.

    Returns:
        ConfidenceScore with calculated level.

    Examples:
        >>> conf = create_fuzzy_confidence(0.95, 0.90, 12345, "Dune")
        >>> conf.should_auto_add()
        True
    """
    return calculate_confidence(
        {"title": title_score, "author": author_score, "isbn": 0.0},
        "fuzzy_title_author",
        {"book_id": book_id, "book_title": book_title, "match_type": "fuzzy"},
    )

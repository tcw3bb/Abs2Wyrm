"""
Fuzzy string matching utilities for book matching.

Provides fuzzy matching functions to compare book titles and author names
with tolerance for minor differences in spelling, formatting, and punctuation.
"""

from difflib import SequenceMatcher
from typing import Optional

from src.matching.normalizers import normalize_title, normalize_author


def fuzzy_match_title(title1: Optional[str], title2: Optional[str]) -> float:
    """
    Calculate fuzzy match score for two book titles.

    Uses normalized titles and SequenceMatcher to calculate similarity.
    Applies bonus for exact matches and penalty for large length differences.

    Args:
        title1: First book title.
        title2: Second book title.

    Returns:
        Match score from 0.0 (no match) to 1.0 (exact match).

    Examples:
        >>> fuzzy_match_title("The Great Gatsby", "Great Gatsby")
        0.95
        >>> fuzzy_match_title("Dune", "Dune: The Complete Novel")
        0.92
        >>> fuzzy_match_title("1984", "Brave New World")
        0.0
    """
    # Handle None/empty strings
    if not title1 or not title2:
        return 0.0

    # Normalize both titles
    norm1 = normalize_title(title1)
    norm2 = normalize_title(title2)

    # Empty after normalization
    if not norm1 or not norm2:
        return 0.0

    # Exact match after normalization
    if norm1 == norm2:
        return 1.0

    # Calculate base similarity
    similarity = SequenceMatcher(None, norm1, norm2).ratio()

    # Apply length penalty for very different lengths
    len1, len2 = len(norm1), len(norm2)
    max_len = max(len1, len2)
    min_len = min(len1, len2)

    if max_len > 0:
        length_ratio = min_len / max_len
        # If one title is less than 50% the length of the other, apply penalty
        if length_ratio < 0.5:
            similarity *= (0.5 + length_ratio / 2)

    return round(similarity, 3)


def fuzzy_match_author(author1: Optional[str], author2: Optional[str]) -> float:
    """
    Calculate fuzzy match score for two author names.

    Uses normalized author names and SequenceMatcher to calculate similarity.
    Handles different name formats (Last, First vs First Last).

    Args:
        author1: First author name.
        author2: Second author name.

    Returns:
        Match score from 0.0 (no match) to 1.0 (exact match).

    Examples:
        >>> fuzzy_match_author("F. Scott Fitzgerald", "Fitzgerald, F Scott")
        0.92
        >>> fuzzy_match_author("Andy Weir", "Weir, Andy")
        1.0
        >>> fuzzy_match_author("J.R.R. Tolkien", "Tolkien, J R R")
        0.95
    """
    # Handle None/empty strings
    if not author1 or not author2:
        return 0.0

    # Normalize both authors
    norm1 = normalize_author(author1)
    norm2 = normalize_author(author2)

    # Empty after normalization
    if not norm1 or not norm2:
        return 0.0

    # Exact match after normalization
    if norm1 == norm2:
        return 1.0

    # Calculate base similarity
    similarity = SequenceMatcher(None, norm1, norm2).ratio()

    # Check if one is contained in the other (for initials vs full names)
    # e.g., "jrr tolkien" vs "j r r tolkien"
    if norm1 in norm2 or norm2 in norm1:
        # Boost similarity for substring matches
        similarity = max(similarity, 0.90)

    return round(similarity, 3)


def fuzzy_match_combined(
    title1: Optional[str],
    author1: Optional[str],
    title2: Optional[str],
    author2: Optional[str],
    title_weight: float = 0.6,
    author_weight: float = 0.4,
) -> float:
    """
    Calculate combined fuzzy match score for title and author.

    Weighted combination of title and author similarity scores.

    Args:
        title1: First book title.
        author1: First book author.
        title2: Second book title.
        author2: Second book author.
        title_weight: Weight for title similarity (default 0.6).
        author_weight: Weight for author similarity (default 0.4).

    Returns:
        Combined match score from 0.0 to 1.0.

    Examples:
        >>> fuzzy_match_combined("Dune", "Frank Herbert", "Dune", "Herbert, Frank")
        0.98
        >>> fuzzy_match_combined("Project Hail Mary", "Andy Weir",
        ...                       "The Martian", "Andy Weir")
        0.52
    """
    # Ensure weights sum to 1.0
    total_weight = title_weight + author_weight
    if total_weight == 0:
        return 0.0

    # Normalize weights
    title_weight = title_weight / total_weight
    author_weight = author_weight / total_weight

    # Calculate individual scores
    title_score = fuzzy_match_title(title1, title2)
    author_score = fuzzy_match_author(author1, author2)

    # Weighted combination
    combined_score = (title_score * title_weight) + (author_score * author_weight)

    return round(combined_score, 3)


def levenshtein_ratio(s1: Optional[str], s2: Optional[str]) -> float:
    """
    Calculate Levenshtein similarity ratio.

    Simple wrapper around SequenceMatcher for raw string comparison
    without normalization.

    Args:
        s1: First string.
        s2: Second string.

    Returns:
        Similarity ratio from 0.0 to 1.0.

    Examples:
        >>> levenshtein_ratio("kitten", "sitting")
        0.571
        >>> levenshtein_ratio("hello", "hello")
        1.0
    """
    if not s1 or not s2:
        return 0.0

    if s1 == s2:
        return 1.0

    return round(SequenceMatcher(None, s1, s2).ratio(), 3)


def calculate_match_confidence(
    title_score: float, author_score: float, has_isbn: bool = False
) -> float:
    """
    Calculate overall match confidence from component scores.

    Combines title and author scores with bonuses for ISBN matches.

    Args:
        title_score: Title similarity score (0.0-1.0).
        author_score: Author similarity score (0.0-1.0).
        has_isbn: Whether ISBN matched (gives confidence boost).

    Returns:
        Overall confidence score (0.0-1.0).

    Examples:
        >>> calculate_match_confidence(0.95, 0.90, has_isbn=False)
        0.93
        >>> calculate_match_confidence(0.85, 0.80, has_isbn=True)
        0.99
    """
    # Base confidence is weighted average (60% title, 40% author)
    base_confidence = (title_score * 0.6) + (author_score * 0.4)

    # ISBN match gives high confidence boost
    if has_isbn:
        # ISBN match is very strong signal - boost to near certainty
        base_confidence = max(base_confidence, 0.95)
        base_confidence = min(base_confidence + 0.04, 0.99)

    return round(base_confidence, 3)

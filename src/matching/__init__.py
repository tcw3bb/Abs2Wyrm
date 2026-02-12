"""
Book matching module for Audiobookshelf to BookWyrm sync.

Provides multi-strategy book matching with confidence scoring.
"""

from src.matching.book_matcher import BookMatcher, MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceLevel, ConfidenceScore
from src.matching.fuzzy_match import (
    fuzzy_match_author,
    fuzzy_match_combined,
    fuzzy_match_title,
)
from src.matching.normalizers import (
    normalize_author,
    normalize_isbn,
    normalize_title,
)

__all__ = [
    # Book matching
    "BookMatcher",
    "MatchResult",
    "MatchStrategy",
    # Confidence scoring
    "ConfidenceScore",
    "ConfidenceLevel",
    # Fuzzy matching
    "fuzzy_match_title",
    "fuzzy_match_author",
    "fuzzy_match_combined",
    # Normalization
    "normalize_title",
    "normalize_author",
    "normalize_isbn",
]

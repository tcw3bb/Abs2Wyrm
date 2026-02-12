"""
Unit tests for fuzzy string matching utilities.

Tests title and author matching with various edge cases and scenarios.
"""

import pytest

from src.matching.fuzzy_match import (
    fuzzy_match_title,
    fuzzy_match_author,
    fuzzy_match_combined,
    levenshtein_ratio,
    calculate_match_confidence,
)


class TestFuzzyMatchTitle:
    """Test title fuzzy matching."""

    def test_should_match_exact_titles(self) -> None:
        """Test exact title matching."""
        assert fuzzy_match_title("Dune", "Dune") == 1.0
        assert fuzzy_match_title("Project Hail Mary", "Project Hail Mary") == 1.0

    def test_should_match_with_article_difference(self) -> None:
        """Test matching when one has article and other doesn't."""
        score = fuzzy_match_title("The Great Gatsby", "Great Gatsby")
        assert score > 0.90  # Should match well after normalization

    def test_should_match_with_punctuation_difference(self) -> None:
        """Test matching with punctuation differences."""
        score = fuzzy_match_title(
            "Harry Potter and the Philosopher's Stone",
            "Harry Potter and the Philosophers Stone",
        )
        assert score > 0.95

    def test_should_match_with_subtitle_difference(self) -> None:
        """Test matching when one has subtitle and other doesn't."""
        score = fuzzy_match_title("Dune", "Dune: The Complete Novel")
        assert score > 0.90  # Subtitle removed in normalization

    def test_should_not_match_different_titles(self) -> None:
        """Test that different titles score low."""
        score = fuzzy_match_title("1984", "Brave New World")
        assert score < 0.3

    def test_should_match_similar_titles(self) -> None:
        """Test matching for similar titles."""
        score = fuzzy_match_title("The Hobbit", "Hobbit")
        assert score > 0.85

    def test_should_handle_case_insensitivity(self) -> None:
        """Test case-insensitive matching."""
        score = fuzzy_match_title("DUNE", "dune")
        assert score == 1.0
        score = fuzzy_match_title("The Great GATSBY", "the great gatsby")
        assert score == 1.0

    def test_should_handle_none_values(self) -> None:
        """Test None handling."""
        assert fuzzy_match_title(None, "Dune") == 0.0
        assert fuzzy_match_title("Dune", None) == 0.0
        assert fuzzy_match_title(None, None) == 0.0

    def test_should_handle_empty_strings(self) -> None:
        """Test empty string handling."""
        assert fuzzy_match_title("", "Dune") == 0.0
        assert fuzzy_match_title("Dune", "") == 0.0
        assert fuzzy_match_title("", "") == 0.0

    def test_should_apply_length_penalty(self) -> None:
        """Test that very different lengths reduce score."""
        # "Dune" vs much longer title
        score = fuzzy_match_title("Dune", "A Very Long Title That Is Completely Different")
        assert score < 0.5

    def test_should_handle_numbers_in_titles(self) -> None:
        """Test titles with numbers."""
        assert fuzzy_match_title("1984", "1984") == 1.0
        score = fuzzy_match_title("2001: A Space Odyssey", "2001")
        assert score > 0.90  # Subtitle removed


class TestFuzzyMatchAuthor:
    """Test author name fuzzy matching."""

    def test_should_match_exact_names(self) -> None:
        """Test exact author name matching."""
        assert fuzzy_match_author("Andy Weir", "Andy Weir") == 1.0
        assert fuzzy_match_author("Isaac Asimov", "Isaac Asimov") == 1.0

    def test_should_match_last_first_format(self) -> None:
        """Test matching 'Last, First' vs 'First Last'."""
        score = fuzzy_match_author("Andy Weir", "Weir, Andy")
        assert score == 1.0  # Normalized to same format

    def test_should_match_with_initials(self) -> None:
        """Test matching with initials."""
        score = fuzzy_match_author("J.R.R. Tolkien", "JRR Tolkien")
        assert score > 0.95

        score = fuzzy_match_author("J. K. Rowling", "JK Rowling")
        assert score > 0.95

    def test_should_match_with_punctuation_difference(self) -> None:
        """Test matching with punctuation differences."""
        score = fuzzy_match_author("O'Brien", "OBrien")
        assert score > 0.90

    def test_should_not_match_different_authors(self) -> None:
        """Test that different authors score low."""
        score = fuzzy_match_author("Andy Weir", "Isaac Asimov")
        assert score < 0.3

    def test_should_handle_full_name_vs_initials(self) -> None:
        """Test matching full name with initials."""
        score = fuzzy_match_author("F. Scott Fitzgerald", "Fitzgerald, F Scott")
        assert score > 0.90

    def test_should_handle_case_insensitivity(self) -> None:
        """Test case-insensitive matching."""
        score = fuzzy_match_author("ANDY WEIR", "andy weir")
        assert score == 1.0

    def test_should_handle_none_values(self) -> None:
        """Test None handling."""
        assert fuzzy_match_author(None, "Andy Weir") == 0.0
        assert fuzzy_match_author("Andy Weir", None) == 0.0
        assert fuzzy_match_author(None, None) == 0.0

    def test_should_handle_empty_strings(self) -> None:
        """Test empty string handling."""
        assert fuzzy_match_author("", "Andy Weir") == 0.0
        assert fuzzy_match_author("Andy Weir", "") == 0.0

    def test_should_boost_substring_matches(self) -> None:
        """Test substring match boosting for initials."""
        # "jrr tolkien" is substring of "j r r tolkien"
        score = fuzzy_match_author("J.R.R. Tolkien", "J. R. R. Tolkien")
        assert score >= 0.90


class TestFuzzyMatchCombined:
    """Test combined title and author matching."""

    def test_should_match_exact_book(self) -> None:
        """Test exact book matching."""
        score = fuzzy_match_combined(
            "Dune", "Frank Herbert", "Dune", "Frank Herbert"
        )
        assert score == 1.0

    def test_should_match_with_author_format_difference(self) -> None:
        """Test matching with author format difference."""
        score = fuzzy_match_combined(
            "Dune", "Frank Herbert", "Dune", "Herbert, Frank"
        )
        assert score > 0.95

    def test_should_match_with_title_variation(self) -> None:
        """Test matching with title variation."""
        score = fuzzy_match_combined(
            "The Martian", "Andy Weir", "Martian", "Andy Weir"
        )
        assert score > 0.90

    def test_should_not_match_different_books(self) -> None:
        """Test that different books score low."""
        score = fuzzy_match_combined(
            "Dune", "Frank Herbert", "Foundation", "Isaac Asimov"
        )
        assert score < 0.3

    def test_should_match_same_author_different_title(self) -> None:
        """Test same author, different title."""
        score = fuzzy_match_combined(
            "Project Hail Mary", "Andy Weir", "The Martian", "Andy Weir"
        )
        # Author matches perfectly, titles don't
        # With 60/40 weighting: 0.4 * 1.0 = 0.4
        assert 0.35 < score < 0.60

    def test_should_respect_custom_weights(self) -> None:
        """Test custom weight parameters."""
        # Same test with different weights
        score1 = fuzzy_match_combined(
            "Project Hail Mary",
            "Andy Weir",
            "The Martian",
            "Andy Weir",
            title_weight=0.8,
            author_weight=0.2,
        )

        score2 = fuzzy_match_combined(
            "Project Hail Mary",
            "Andy Weir",
            "The Martian",
            "Andy Weir",
            title_weight=0.2,
            author_weight=0.8,
        )

        # With more author weight, score should be higher (author matches)
        assert score2 > score1

    def test_should_handle_none_values(self) -> None:
        """Test None handling."""
        score = fuzzy_match_combined(None, "Author", "Title", "Author")
        assert score < 1.0  # Title doesn't match

    def test_should_handle_missing_author(self) -> None:
        """Test handling of missing author."""
        score = fuzzy_match_combined("Dune", None, "Dune", "Frank Herbert")
        # Only title matches, author doesn't
        assert 0.5 < score < 0.7


class TestLevenshteinRatio:
    """Test Levenshtein distance ratio."""

    def test_should_match_identical_strings(self) -> None:
        """Test identical string matching."""
        assert levenshtein_ratio("hello", "hello") == 1.0
        assert levenshtein_ratio("test", "test") == 1.0

    def test_should_calculate_similarity(self) -> None:
        """Test similarity calculation."""
        score = levenshtein_ratio("kitten", "sitting")
        assert 0.5 < score < 0.7

    def test_should_be_case_sensitive(self) -> None:
        """Test case sensitivity."""
        score = levenshtein_ratio("Hello", "hello")
        assert score < 1.0

    def test_should_handle_empty_strings(self) -> None:
        """Test empty string handling."""
        assert levenshtein_ratio("", "test") == 0.0
        assert levenshtein_ratio("test", "") == 0.0

    def test_should_handle_none_values(self) -> None:
        """Test None handling."""
        assert levenshtein_ratio(None, "test") == 0.0
        assert levenshtein_ratio("test", None) == 0.0


class TestCalculateMatchConfidence:
    """Test match confidence calculation."""

    def test_should_calculate_base_confidence(self) -> None:
        """Test base confidence calculation."""
        # 60% title + 40% author
        confidence = calculate_match_confidence(1.0, 1.0, has_isbn=False)
        assert confidence == 1.0

        confidence = calculate_match_confidence(0.9, 0.8, has_isbn=False)
        assert confidence == pytest.approx(0.86, abs=0.01)  # 0.9*0.6 + 0.8*0.4

    def test_should_boost_confidence_with_isbn(self) -> None:
        """Test ISBN confidence boost."""
        base_confidence = calculate_match_confidence(0.7, 0.6, has_isbn=False)
        isbn_confidence = calculate_match_confidence(0.7, 0.6, has_isbn=True)

        assert isbn_confidence > base_confidence
        assert isbn_confidence >= 0.95

    def test_should_cap_confidence_at_99_percent(self) -> None:
        """Test confidence capping."""
        confidence = calculate_match_confidence(1.0, 1.0, has_isbn=True)
        assert confidence <= 0.99

    def test_should_handle_low_scores(self) -> None:
        """Test low score handling."""
        confidence = calculate_match_confidence(0.2, 0.1, has_isbn=False)
        assert confidence < 0.2

    def test_should_handle_zero_scores(self) -> None:
        """Test zero score handling."""
        confidence = calculate_match_confidence(0.0, 0.0, has_isbn=False)
        assert confidence == 0.0

    def test_should_apply_correct_weights(self) -> None:
        """Test weight application (60/40)."""
        # Pure title match (100% title, 0% author)
        confidence = calculate_match_confidence(1.0, 0.0, has_isbn=False)
        assert confidence == 0.6

        # Pure author match (0% title, 100% author)
        confidence = calculate_match_confidence(0.0, 1.0, has_isbn=False)
        assert confidence == 0.4

"""
Unit tests for confidence scoring.

Tests confidence calculation, level determination, and action recommendations.
"""

import pytest

from src.matching.confidence import (
    ConfidenceLevel,
    ConfidenceScore,
    calculate_confidence,
    create_asin_confidence,
    create_fuzzy_confidence,
    create_isbn_confidence,
    get_action_for_confidence,
    get_confidence_level,
)


class TestConfidenceLevel:
    """Test ConfidenceLevel enum."""

    def test_should_have_all_levels(self) -> None:
        """Test all confidence levels exist."""
        assert ConfidenceLevel.VERY_HIGH.value == "very_high"
        assert ConfidenceLevel.HIGH.value == "high"
        assert ConfidenceLevel.MEDIUM.value == "medium"
        assert ConfidenceLevel.LOW.value == "low"


class TestConfidenceScore:
    """Test ConfidenceScore dataclass."""

    def test_should_create_confidence_score(self) -> None:
        """Test ConfidenceScore creation."""
        score = ConfidenceScore(
            score=0.95,
            level=ConfidenceLevel.VERY_HIGH,
            strategy="isbn_exact",
            details={"isbn": "9780123456789"},
            action="auto_add",
        )

        assert score.score == 0.95
        assert score.level == ConfidenceLevel.VERY_HIGH
        assert score.strategy == "isbn_exact"
        assert score.action == "auto_add"

    def test_should_auto_add_for_high_confidence(self) -> None:
        """Test auto_add for VERY_HIGH and HIGH."""
        score = ConfidenceScore(
            score=0.96,
            level=ConfidenceLevel.VERY_HIGH,
            strategy="isbn",
            details={},
            action="auto_add",
        )
        assert score.should_auto_add() is True
        assert score.should_suggest() is False
        assert score.should_skip() is False

        score.level = ConfidenceLevel.HIGH
        assert score.should_auto_add() is True

    def test_should_suggest_for_medium_confidence(self) -> None:
        """Test suggest for MEDIUM."""
        score = ConfidenceScore(
            score=0.85,
            level=ConfidenceLevel.MEDIUM,
            strategy="fuzzy",
            details={},
            action="suggest",
        )
        assert score.should_auto_add() is False
        assert score.should_suggest() is True
        assert score.should_skip() is False

    def test_should_skip_for_low_confidence(self) -> None:
        """Test skip for LOW."""
        score = ConfidenceScore(
            score=0.50,
            level=ConfidenceLevel.LOW,
            strategy="fuzzy",
            details={},
            action="skip",
        )
        assert score.should_auto_add() is False
        assert score.should_suggest() is False
        assert score.should_skip() is True

    def test_should_convert_to_dict(self) -> None:
        """Test dictionary conversion."""
        score = ConfidenceScore(
            score=0.95,
            level=ConfidenceLevel.VERY_HIGH,
            strategy="isbn_exact",
            details={"isbn": "9780123456789"},
            action="auto_add",
        )

        result = score.to_dict()

        assert result["score"] == 0.95
        assert result["level"] == "very_high"
        assert result["strategy"] == "isbn_exact"
        assert result["action"] == "auto_add"
        assert result["details"]["isbn"] == "9780123456789"


class TestGetConfidenceLevel:
    """Test confidence level determination."""

    def test_should_return_very_high_for_95_plus(self) -> None:
        """Test VERY_HIGH for scores >= 95%."""
        assert get_confidence_level(0.95) == ConfidenceLevel.VERY_HIGH
        assert get_confidence_level(0.99) == ConfidenceLevel.VERY_HIGH
        assert get_confidence_level(1.0) == ConfidenceLevel.VERY_HIGH

    def test_should_return_high_for_90_to_94(self) -> None:
        """Test HIGH for scores 90-94%."""
        assert get_confidence_level(0.90) == ConfidenceLevel.HIGH
        assert get_confidence_level(0.92) == ConfidenceLevel.HIGH
        assert get_confidence_level(0.94) == ConfidenceLevel.HIGH

    def test_should_return_medium_for_80_to_89(self) -> None:
        """Test MEDIUM for scores 80-89%."""
        assert get_confidence_level(0.80) == ConfidenceLevel.MEDIUM
        assert get_confidence_level(0.85) == ConfidenceLevel.MEDIUM
        assert get_confidence_level(0.89) == ConfidenceLevel.MEDIUM

    def test_should_return_low_for_below_80(self) -> None:
        """Test LOW for scores < 80%."""
        assert get_confidence_level(0.79) == ConfidenceLevel.LOW
        assert get_confidence_level(0.50) == ConfidenceLevel.LOW
        assert get_confidence_level(0.0) == ConfidenceLevel.LOW


class TestGetActionForConfidence:
    """Test action recommendation."""

    def test_should_auto_add_for_high_scores(self) -> None:
        """Test auto_add for scores >= 90%."""
        assert get_action_for_confidence(0.95) == "auto_add"
        assert get_action_for_confidence(0.90) == "auto_add"

    def test_should_suggest_for_medium_scores(self) -> None:
        """Test suggest for scores 80-89%."""
        assert get_action_for_confidence(0.85) == "suggest"
        assert get_action_for_confidence(0.80) == "suggest"

    def test_should_skip_for_low_scores(self) -> None:
        """Test skip for scores < 80%."""
        assert get_action_for_confidence(0.79) == "skip"
        assert get_action_for_confidence(0.50) == "skip"


class TestCalculateConfidence:
    """Test confidence calculation."""

    def test_should_calculate_from_title_and_author(self) -> None:
        """Test base confidence calculation."""
        scores = {"title": 1.0, "author": 1.0, "isbn": 0.0}
        conf = calculate_confidence(scores, "fuzzy_title_author")

        assert conf.score == 1.0
        assert conf.level == ConfidenceLevel.VERY_HIGH
        assert conf.action == "auto_add"

    def test_should_apply_60_40_weighting(self) -> None:
        """Test 60/40 title/author weighting."""
        scores = {"title": 0.9, "author": 0.8, "isbn": 0.0}
        conf = calculate_confidence(scores, "fuzzy")

        # 0.9 * 0.6 + 0.8 * 0.4 = 0.54 + 0.32 = 0.86
        assert conf.score == pytest.approx(0.86, abs=0.01)
        assert conf.level == ConfidenceLevel.MEDIUM

    def test_should_boost_confidence_with_isbn(self) -> None:
        """Test ISBN confidence boost."""
        scores = {"title": 0.7, "author": 0.6, "isbn": 1.0}
        conf = calculate_confidence(scores, "isbn_exact")

        assert conf.score >= 0.95  # ISBN boost
        assert conf.level == ConfidenceLevel.VERY_HIGH

    def test_should_cap_confidence_at_99_percent(self) -> None:
        """Test confidence capping."""
        scores = {"title": 1.0, "author": 1.0, "isbn": 1.0}
        conf = calculate_confidence(scores, "isbn_exact")

        assert conf.score <= 0.99

    def test_should_handle_missing_scores(self) -> None:
        """Test handling of missing scores."""
        scores = {"title": 0.9}  # No author or ISBN
        conf = calculate_confidence(scores, "title_only")

        # 0.9 * 0.6 + 0.0 * 0.4 = 0.54
        assert conf.score == pytest.approx(0.54, abs=0.01)

    def test_should_include_details(self) -> None:
        """Test details inclusion."""
        scores = {"title": 0.95, "author": 0.90, "isbn": 0.0}
        extra_details = {"book_id": 123, "book_title": "Dune"}
        conf = calculate_confidence(scores, "fuzzy", extra_details)

        assert conf.details["title_score"] == 0.95
        assert conf.details["author_score"] == 0.90
        assert conf.details["book_id"] == 123
        assert conf.details["book_title"] == "Dune"

    def test_should_set_correct_strategy(self) -> None:
        """Test strategy is set correctly."""
        scores = {"title": 0.95, "author": 0.90}
        conf = calculate_confidence(scores, "fuzzy_title_author")

        assert conf.strategy == "fuzzy_title_author"


class TestCreateISBNConfidence:
    """Test ISBN confidence creation."""

    def test_should_create_high_confidence(self) -> None:
        """Test ISBN creates VERY_HIGH confidence."""
        conf = create_isbn_confidence("9780123456789", 12345)

        assert conf.score == 0.99
        assert conf.level == ConfidenceLevel.VERY_HIGH
        assert conf.action == "auto_add"
        assert conf.strategy == "isbn_exact"

    def test_should_include_isbn_details(self) -> None:
        """Test ISBN details included."""
        conf = create_isbn_confidence("9780123456789", 12345)

        assert conf.details["isbn"] == "9780123456789"
        assert conf.details["book_id"] == 12345
        assert conf.details["match_type"] == "exact"

    def test_should_auto_add(self) -> None:
        """Test ISBN match auto-adds."""
        conf = create_isbn_confidence("9780123456789", 12345)

        assert conf.should_auto_add() is True
        assert conf.should_suggest() is False
        assert conf.should_skip() is False


class TestCreateASINConfidence:
    """Test ASIN confidence creation."""

    def test_should_create_high_confidence(self) -> None:
        """Test ASIN creates VERY_HIGH confidence."""
        conf = create_asin_confidence("B08FHBV4ZX", 12345)

        assert conf.score == 0.98
        assert conf.level == ConfidenceLevel.VERY_HIGH
        assert conf.action == "auto_add"
        assert conf.strategy == "asin_exact"

    def test_should_include_asin_details(self) -> None:
        """Test ASIN details included."""
        conf = create_asin_confidence("B08FHBV4ZX", 12345)

        assert conf.details["asin"] == "B08FHBV4ZX"
        assert conf.details["book_id"] == 12345
        assert conf.details["match_type"] == "exact"

    def test_should_auto_add(self) -> None:
        """Test ASIN match auto-adds."""
        conf = create_asin_confidence("B08FHBV4ZX", 12345)

        assert conf.should_auto_add() is True


class TestCreateFuzzyConfidence:
    """Test fuzzy match confidence creation."""

    def test_should_create_from_fuzzy_scores(self) -> None:
        """Test fuzzy confidence creation."""
        conf = create_fuzzy_confidence(0.95, 0.90, 12345, "Dune")

        assert conf.score > 0.90
        assert conf.strategy == "fuzzy_title_author"

    def test_should_auto_add_for_high_scores(self) -> None:
        """Test fuzzy with high scores auto-adds."""
        conf = create_fuzzy_confidence(0.95, 0.95, 12345, "Dune")

        assert conf.should_auto_add() is True

    def test_should_suggest_for_medium_scores(self) -> None:
        """Test fuzzy with medium scores suggests."""
        conf = create_fuzzy_confidence(0.85, 0.85, 12345, "Dune")

        assert conf.should_suggest() is True

    def test_should_skip_for_low_scores(self) -> None:
        """Test fuzzy with low scores skips."""
        conf = create_fuzzy_confidence(0.50, 0.50, 12345, "Dune")

        assert conf.should_skip() is True

    def test_should_include_fuzzy_details(self) -> None:
        """Test fuzzy details included."""
        conf = create_fuzzy_confidence(0.95, 0.90, 12345, "Dune")

        assert conf.details["book_id"] == 12345
        assert conf.details["book_title"] == "Dune"
        assert conf.details["match_type"] == "fuzzy"
        assert conf.details["title_score"] == 0.95
        assert conf.details["author_score"] == 0.90

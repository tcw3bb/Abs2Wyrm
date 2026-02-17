"""
Unit tests for text normalization utilities.

Tests book title, author name, and ISBN normalization
for consistent matching.
"""

from src.matching.normalizers import (
    calculate_isbn13_check_digit,
    isbn10_to_isbn13,
    normalize_author,
    normalize_isbn,
    normalize_title,
    normalize_whitespace,
    remove_articles,
    remove_subtitle,
)


class TestNormalizeTitle:
    """Test title normalization."""

    def test_should_convert_to_lowercase(self) -> None:
        """Test lowercase conversion."""
        assert normalize_title("The Great Gatsby") == "great gatsby"
        assert normalize_title("PROJECT HAIL MARY") == "project hail mary"

    def test_should_remove_leading_article_the(self) -> None:
        """Test removal of 'The' article."""
        assert normalize_title("The Hobbit") == "hobbit"
        assert normalize_title("the great gatsby") == "great gatsby"

    def test_should_remove_leading_article_a(self) -> None:
        """Test removal of 'A' article."""
        assert normalize_title("A Tale of Two Cities") == "tale of two cities"
        assert normalize_title("a brief history of time") == "brief history of time"

    def test_should_remove_leading_article_an(self) -> None:
        """Test removal of 'An' article."""
        assert normalize_title("An American Tragedy") == "american tragedy"
        assert normalize_title("an inconvenient truth") == "inconvenient truth"

    def test_should_remove_subtitle_after_colon(self) -> None:
        """Test subtitle removal with colon."""
        assert normalize_title("Dune: The Complete Novel") == "dune"
        assert normalize_title("1984: A Novel") == "1984"

    def test_should_remove_subtitle_after_dash(self) -> None:
        """Test subtitle removal with dash."""
        assert normalize_title("Project Hail Mary - A Novel") == "project hail mary"
        assert (
            normalize_title("The Martian - A Story of Survival")
            == "martian"  # "The" removed
        )

    def test_should_remove_subtitle_after_em_dash(self) -> None:
        """Test subtitle removal with em dash."""
        assert normalize_title("Foundation — The Galactic Empire") == "foundation"

    def test_should_remove_punctuation(self) -> None:
        """Test punctuation removal."""
        assert (
            normalize_title("Harry Potter and the Philosopher's Stone")
            == "harry potter and the philosophers stone"
        )
        assert normalize_title("It's a Wonderful Life!") == "its a wonderful life"
        assert normalize_title("Who Goes There?") == "who goes there"

    def test_should_remove_extra_whitespace(self) -> None:
        """Test whitespace normalization."""
        assert normalize_title("The   Great    Gatsby") == "great gatsby"
        assert normalize_title("Dune: The Novel") == "dune"  # Subtitle removed by colon

    def test_should_handle_empty_string(self) -> None:
        """Test empty string handling."""
        assert normalize_title("") == ""
        assert normalize_title("   ") == ""

    def test_should_handle_none(self) -> None:
        """Test None handling."""
        assert normalize_title(None) == ""

    def test_should_not_remove_article_in_middle(self) -> None:
        """Test that articles are only removed at start."""
        assert normalize_title("Beauty and the Beast") == "beauty and the beast"
        assert normalize_title("Theater of War") == "theater of war"

    def test_should_handle_numbers(self) -> None:
        """Test title with numbers."""
        assert normalize_title("1984") == "1984"
        assert (
            normalize_title("Catch-22") == "catch"
        )  # Hyphen triggers subtitle removal
        assert normalize_title("2001: A Space Odyssey") == "2001"


class TestNormalizeAuthor:
    """Test author name normalization."""

    def test_should_convert_to_lowercase(self) -> None:
        """Test lowercase conversion."""
        assert normalize_author("Andy Weir") == "andy weir"
        assert normalize_author("ISAAC ASIMOV") == "isaac asimov"

    def test_should_handle_last_first_format(self) -> None:
        """Test 'Last, First' format conversion."""
        assert normalize_author("Fitzgerald, F. Scott") == "f scott fitzgerald"
        assert normalize_author("Tolkien, J.R.R.") == "jrr tolkien"
        assert normalize_author("King, Stephen") == "stephen king"

    def test_should_remove_punctuation(self) -> None:
        """Test punctuation removal."""
        assert normalize_author("J.R.R. Tolkien") == "jrr tolkien"
        assert normalize_author("J. K. Rowling") == "j k rowling"
        assert normalize_author("E. E. Cummings") == "e e cummings"

    def test_should_remove_apostrophes(self) -> None:
        """Test apostrophe removal."""
        assert normalize_author("O'Brien") == "obrien"
        assert normalize_author("d'Artagnon") == "dartagnon"

    def test_should_normalize_whitespace(self) -> None:
        """Test whitespace normalization."""
        assert normalize_author("Neil   Gaiman") == "neil gaiman"
        assert normalize_author("Terry\tPratchett") == "terry pratchett"

    def test_should_handle_empty_string(self) -> None:
        """Test empty string handling."""
        assert normalize_author("") == ""
        assert normalize_author("   ") == ""

    def test_should_handle_none(self) -> None:
        """Test None handling."""
        assert normalize_author(None) == ""

    def test_should_handle_multiple_commas(self) -> None:
        """Test multiple comma handling (only split on first)."""
        assert normalize_author("King, Stephen, Jr.") == "stephen jr king"

    def test_should_handle_suffixes(self) -> None:
        """Test name suffixes."""
        assert normalize_author("Martin Luther King, Jr.") == "jr martin luther king"


class TestNormalizeISBN:
    """Test ISBN normalization."""

    def test_should_remove_hyphens_from_isbn13(self) -> None:
        """Test hyphen removal from ISBN-13."""
        assert normalize_isbn("978-0-12345-678-9") == "9780123456789"
        assert normalize_isbn("978-1-234-56789-0") == "9781234567890"

    def test_should_accept_isbn13_without_hyphens(self) -> None:
        """Test ISBN-13 without hyphens."""
        assert normalize_isbn("9780123456789") == "9780123456789"

    def test_should_convert_isbn10_to_isbn13(self) -> None:
        """Test ISBN-10 to ISBN-13 conversion."""
        # ISBN-10: 0306406152 → ISBN-13: 9780306406157
        result = normalize_isbn("0306406152")
        assert len(result) == 13
        assert result.startswith("978")

    def test_should_handle_isbn10_with_hyphens(self) -> None:
        """Test ISBN-10 with hyphens."""
        result = normalize_isbn("0-306-40615-2")
        assert len(result) == 13
        assert result.startswith("978")

    def test_should_handle_isbn10_with_x_check_digit(self) -> None:
        """Test ISBN-10 with X check digit."""
        result = normalize_isbn("043942089X")
        assert len(result) == 13
        assert result.startswith("978")

    def test_should_return_empty_for_invalid_isbn(self) -> None:
        """Test invalid ISBN handling."""
        assert normalize_isbn("invalid") == ""
        assert normalize_isbn("123") == ""
        assert normalize_isbn("12345678901234") == ""  # Too long

    def test_should_handle_empty_string(self) -> None:
        """Test empty string handling."""
        assert normalize_isbn("") == ""
        assert normalize_isbn("   ") == ""

    def test_should_handle_none(self) -> None:
        """Test None handling."""
        assert normalize_isbn(None) == ""

    def test_should_remove_spaces(self) -> None:
        """Test space removal."""
        assert normalize_isbn("978 0 12345 678 9") == "9780123456789"


class TestISBN10ToISBN13:
    """Test ISBN-10 to ISBN-13 conversion."""

    def test_should_convert_valid_isbn10(self) -> None:
        """Test valid ISBN-10 conversion."""
        result = isbn10_to_isbn13("0306406152")
        assert len(result) == 13
        assert result.startswith("978")
        assert result[:12] == "978030640615"

    def test_should_return_empty_for_invalid_length(self) -> None:
        """Test invalid length handling."""
        assert isbn10_to_isbn13("123") == ""
        assert isbn10_to_isbn13("12345678901") == ""

    def test_should_return_empty_for_non_digits(self) -> None:
        """Test non-digit handling."""
        assert isbn10_to_isbn13("abcdefghij") == ""


class TestCalculateISBN13CheckDigit:
    """Test ISBN-13 check digit calculation."""

    def test_should_calculate_correct_check_digit(self) -> None:
        """Test check digit calculation."""
        # 978030640615 → check digit should be 7
        # Calculation: (9*1 + 7*3 + 8*1 + 0*3 + 3*1 + 0*3 + 6*1 + 4*3 + 0*1 + 6*3 + 1*1 + 5*3)
        # = 9 + 21 + 8 + 0 + 3 + 0 + 6 + 12 + 0 + 18 + 1 + 15 = 93
        # (10 - (93 % 10)) % 10 = (10 - 3) % 10 = 7
        assert calculate_isbn13_check_digit("978030640615") == 7

    def test_should_return_zero_for_invalid_length(self) -> None:
        """Test invalid length handling."""
        assert calculate_isbn13_check_digit("123") == 0
        assert calculate_isbn13_check_digit("1234567890123") == 0

    def test_should_return_zero_for_non_digits(self) -> None:
        """Test non-digit handling."""
        assert calculate_isbn13_check_digit("abcdefghijkl") == 0


class TestRemoveArticles:
    """Test article removal."""

    def test_should_remove_the(self) -> None:
        """Test 'the' removal."""
        assert remove_articles("the great gatsby") == "great gatsby"
        assert remove_articles("the hobbit") == "hobbit"

    def test_should_remove_a(self) -> None:
        """Test 'a' removal."""
        assert remove_articles("a tale of two cities") == "tale of two cities"

    def test_should_remove_an(self) -> None:
        """Test 'an' removal."""
        assert remove_articles("an american tragedy") == "american tragedy"

    def test_should_not_remove_article_in_middle(self) -> None:
        """Test that articles in middle are preserved."""
        assert remove_articles("beauty and the beast") == "beauty and the beast"
        assert remove_articles("theater of war") == "theater of war"

    def test_should_preserve_article_as_whole_word(self) -> None:
        """Test that article prefix in words is preserved."""
        assert remove_articles("theater") == "theater"
        assert remove_articles("another") == "another"


class TestRemoveSubtitle:
    """Test subtitle removal."""

    def test_should_remove_after_colon(self) -> None:
        """Test subtitle removal after colon."""
        assert remove_subtitle("Dune: The Complete Novel") == "Dune"
        assert remove_subtitle("1984: A Novel") == "1984"

    def test_should_remove_after_dash(self) -> None:
        """Test subtitle removal after dash."""
        assert remove_subtitle("Project Hail Mary - A Novel") == "Project Hail Mary"

    def test_should_remove_after_em_dash(self) -> None:
        """Test subtitle removal after em dash."""
        assert remove_subtitle("Foundation — The Empire") == "Foundation"

    def test_should_strip_whitespace(self) -> None:
        """Test whitespace stripping."""
        assert remove_subtitle("Dune:  ") == "Dune"
        assert remove_subtitle("Title - ") == "Title"


class TestNormalizeWhitespace:
    """Test whitespace normalization."""

    def test_should_normalize_multiple_spaces(self) -> None:
        """Test multiple space normalization."""
        assert normalize_whitespace("hello    world") == "hello world"
        assert normalize_whitespace("foo  bar  baz") == "foo bar baz"

    def test_should_normalize_tabs_and_newlines(self) -> None:
        """Test tab and newline normalization."""
        assert normalize_whitespace("hello\tworld") == "hello world"
        assert normalize_whitespace("hello\nworld") == "hello world"
        assert normalize_whitespace("hello\n\t  world") == "hello world"

    def test_should_strip_leading_trailing_whitespace(self) -> None:
        """Test leading/trailing whitespace removal."""
        assert normalize_whitespace("  hello world  ") == "hello world"
        assert normalize_whitespace("\thello world\n") == "hello world"

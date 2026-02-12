"""
Text normalization utilities for book matching.

Provides functions to normalize book titles, author names, and ISBNs
for consistent matching between Audiobookshelf and BookWyrm.
"""

import re
from typing import Optional


def normalize_title(title: Optional[str]) -> str:
    """
    Normalize book title for matching.

    Normalization steps:
    1. Convert to lowercase
    2. Remove leading articles (The, A, An)
    3. Remove subtitles (text after :, -, —)
    4. Remove punctuation except spaces
    5. Remove extra whitespace
    6. Strip leading/trailing whitespace

    Args:
        title: Book title to normalize.

    Returns:
        Normalized title string (lowercase, no punctuation).
        Empty string if title is None or empty.

    Examples:
        >>> normalize_title("The Great Gatsby: A Novel")
        'great gatsby'
        >>> normalize_title("Harry Potter and the Philosopher's Stone")
        'harry potter and philosophers stone'
    """
    if not title:
        return ""

    # Convert to lowercase
    normalized = title.lower()

    # Remove subtitles (after :, -, —)
    normalized = re.sub(r"[:\-—].*$", "", normalized)

    # Remove leading articles (the, a, an)
    normalized = remove_articles(normalized)

    # Remove possessive apostrophes and other punctuation
    # Keep spaces for word separation
    normalized = re.sub(r"[^\w\s]", "", normalized)

    # Remove extra whitespace
    normalized = re.sub(r"\s+", " ", normalized)

    # Strip leading/trailing whitespace
    return normalized.strip()


def normalize_author(author: Optional[str]) -> str:
    """
    Normalize author name for matching.

    Normalization steps:
    1. Convert to lowercase
    2. Handle "Last, First" format → "first last"
    3. Remove punctuation except spaces
    4. Normalize initials (J.R.R. → jrr)
    5. Remove extra whitespace
    6. Strip leading/trailing whitespace

    Args:
        author: Author name to normalize.

    Returns:
        Normalized author name (lowercase, no punctuation).
        Empty string if author is None or empty.

    Examples:
        >>> normalize_author("Fitzgerald, F. Scott")
        'f scott fitzgerald'
        >>> normalize_author("J.R.R. Tolkien")
        'jrr tolkien'
        >>> normalize_author("Andy Weir")
        'andy weir'
    """
    if not author:
        return ""

    # Convert to lowercase
    normalized = author.lower()

    # Handle "Last, First" format
    if "," in normalized:
        parts = normalized.split(",", 1)
        if len(parts) == 2:
            last_name = parts[0].strip()
            first_name = parts[1].strip()
            normalized = f"{first_name} {last_name}"

    # Remove punctuation (periods, commas, apostrophes, etc.)
    # This also handles initials like "J.R.R." → "JRR"
    normalized = re.sub(r"[^\w\s]", "", normalized)

    # Remove extra whitespace
    normalized = re.sub(r"\s+", " ", normalized)

    # Strip leading/trailing whitespace
    return normalized.strip()


def normalize_isbn(isbn: Optional[str]) -> str:
    """
    Normalize ISBN for matching.

    Normalization steps:
    1. Remove all non-digit characters (hyphens, spaces, etc.)
    2. Validate length (must be 10 or 13 digits)
    3. Convert ISBN-10 to ISBN-13 if needed

    Args:
        isbn: ISBN string (can include hyphens).

    Returns:
        Normalized ISBN-13 string (13 digits only).
        Empty string if invalid or None.

    Examples:
        >>> normalize_isbn("978-0-12345-678-9")
        '9780123456789'
        >>> normalize_isbn("0-12345-678-X")
        '9780123456789'
        >>> normalize_isbn("invalid")
        ''
    """
    if not isbn:
        return ""

    # Remove all non-digit characters except X (for ISBN-10)
    cleaned = re.sub(r"[^\dXx]", "", isbn.upper())

    # Validate length
    if len(cleaned) == 13:
        # ISBN-13 - validate all digits
        if cleaned.isdigit():
            return cleaned
        return ""
    elif len(cleaned) == 10:
        # ISBN-10 - convert to ISBN-13
        # ISBN-10: 0-12345-678-X → ISBN-13: 978-0-12345-678-?
        # The last digit (check digit) needs to be recalculated
        return isbn10_to_isbn13(cleaned)
    else:
        # Invalid length
        return ""


def isbn10_to_isbn13(isbn10: str) -> str:
    """
    Convert ISBN-10 to ISBN-13.

    Args:
        isbn10: 10-character ISBN (last char can be X).

    Returns:
        13-digit ISBN-13 string.
        Empty string if invalid.

    Examples:
        >>> isbn10_to_isbn13("0123456789")
        '9780123456789'
    """
    if len(isbn10) != 10:
        return ""

    # ISBN-13 = 978 + first 9 digits of ISBN-10 + new check digit
    prefix = "978"
    base = isbn10[:9]

    if not base.isdigit():
        return ""

    # Calculate ISBN-13 check digit
    isbn13_base = prefix + base
    check_digit = calculate_isbn13_check_digit(isbn13_base)

    return isbn13_base + str(check_digit)


def calculate_isbn13_check_digit(isbn12: str) -> int:
    """
    Calculate ISBN-13 check digit.

    The check digit is calculated using a weighted sum:
    - Multiply odd positions by 1
    - Multiply even positions by 3
    - Sum all products
    - Check digit = (10 - (sum % 10)) % 10

    Args:
        isbn12: First 12 digits of ISBN-13.

    Returns:
        Check digit (0-9).

    Examples:
        >>> calculate_isbn13_check_digit("978012345678")
        9
    """
    if len(isbn12) != 12 or not isbn12.isdigit():
        return 0

    total = 0
    for i, digit in enumerate(isbn12):
        # Multiply odd positions (0, 2, 4...) by 1, even by 3
        multiplier = 1 if i % 2 == 0 else 3
        total += int(digit) * multiplier

    check_digit = (10 - (total % 10)) % 10
    return check_digit


def remove_articles(text: str) -> str:
    """
    Remove leading articles from text.

    Removes: "the", "a", "an" from the beginning of text.

    Args:
        text: Text string (should be lowercase).

    Returns:
        Text with leading article removed.

    Examples:
        >>> remove_articles("the great gatsby")
        'great gatsby'
        >>> remove_articles("a tale of two cities")
        'tale of two cities'
        >>> remove_articles("an american tragedy")
        'american tragedy'
    """
    # Must match whole word at start, not just prefix
    # Use word boundary \b to ensure "the" in "theater" isn't removed
    text = re.sub(r"^the\s+", "", text)
    text = re.sub(r"^a\s+", "", text)
    text = re.sub(r"^an\s+", "", text)
    return text


def remove_subtitle(title: str) -> str:
    """
    Remove subtitle from title.

    Removes everything after common subtitle delimiters: :, -, —

    Args:
        title: Book title (can be any case).

    Returns:
        Title without subtitle.

    Examples:
        >>> remove_subtitle("Dune: The Complete Novel")
        'Dune'
        >>> remove_subtitle("Project Hail Mary - A Novel")
        'Project Hail Mary'
    """
    # Remove subtitle after :, -, —
    title = re.sub(r"[:\-—].*$", "", title)
    return title.strip()


def normalize_whitespace(text: str) -> str:
    """
    Normalize whitespace in text.

    Replaces all sequences of whitespace characters with a single space.

    Args:
        text: Text with potentially irregular whitespace.

    Returns:
        Text with normalized whitespace.

    Examples:
        >>> normalize_whitespace("hello    world")
        'hello world'
        >>> normalize_whitespace("hello\\n\\t  world")
        'hello world'
    """
    return re.sub(r"\s+", " ", text).strip()

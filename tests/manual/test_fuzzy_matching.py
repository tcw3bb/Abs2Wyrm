#!/usr/bin/env python3
"""Quick test of fuzzy matching with simple titles."""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession
from src.matching.book_matcher import BookMatcher


async def test_fuzzy():
    """Test fuzzy matching."""

    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    async with BookWyrmSession(
        domain=domain, username=username, password=password
    ) as session:
        await session.login()

        client = BookWyrmClient(session)
        matcher = BookMatcher(client, min_confidence=0.80)

        # Try a book that should have exact title match
        test_books = [
            {
                "title": "1984",
                "author": "George Orwell",
            },
            {
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
            },
            {
                "title": "The Great Gatsby",
                "author": "F. Scott Fitzgerald",
            },
        ]

        for test_book in test_books:
            print(f"\nTesting: '{test_book['title']}' by '{test_book['author']}'")
            result = await matcher.match_book(test_book)

            print(f"  Success: {result.success}")
            print(f"  Book ID: {result.book_id}")
            print(f"  Confidence: {result.confidence.score:.3f}")
            print(f"  Strategy: {result.strategy.value}")
            print(f"  Auto-add: {result.is_auto_addable()}")

            if result.candidates:
                print(
                    f"  Top match: '{result.candidates[0].title}' by '{result.candidates[0].author}'"
                )


if __name__ == "__main__":
    asyncio.run(test_fuzzy())

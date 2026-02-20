#!/usr/bin/env python3
"""
Create a real book with full metadata on BookWyrm.

Uses "The Hobbit" by J.R.R. Tolkien as test data.
"""

import asyncio
import sys

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Real book metadata: The Hobbit by J.R.R. Tolkien
BOOK_DATA = {
    "title": "The Hobbit, or There and Back Again",
    "author": "J.R.R. Tolkien",
    "isbn": "9780547928227",  # ISBN-13 for a real edition
    "asin": "B0079KT81G",  # Amazon ASIN
    "description": "Bilbo Baggins is a hobbit who enjoys a comfortable, unambitious life, rarely traveling any farther than his pantry or cellar. But his contentment is disturbed when the wizard Gandalf and a company of dwarves arrive on his doorstep one day to whisk him away on an adventure.",
}


async def main():
    """Create a real book with full metadata."""
    print("=" * 70)
    print("Creating Real Book on BookWyrm: The Hobbit")
    print("=" * 70)
    print()

    session = BookWyrmSession("http://127.0.0.1:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    try:
        print("Step 1: Logging in...")
        await session.login()
        print("✓ Logged in successfully")
        print()

        print("Step 2: Creating book with metadata:")
        print(f"  Title:  {BOOK_DATA['title']}")
        print(f"  Author: {BOOK_DATA['author']}")
        print(f"  ISBN:   {BOOK_DATA['isbn']}")
        print(f"  ASIN:   {BOOK_DATA['asin']}")
        print(f"  Description: {BOOK_DATA['description'][:60]}...")
        print()

        # Note: Not including description yet since we saw ISBN causes issues
        # Let's test with just ISBN first
        print("Step 3: Attempting creation...")
        book_id = await client.create_book_from_metadata(
            title=BOOK_DATA["title"],
            author=BOOK_DATA["author"],
            isbn=BOOK_DATA["isbn"],
            asin=BOOK_DATA["asin"],
        )

        print()
        print("=" * 70)
        print(f"✓✓✓ SUCCESS! Book created with ID: {book_id}")
        print("=" * 70)
        print()
        print(f"View the book at: http://127.0.0.1:8081/book/{book_id}")
        print()

        # Verify it exists
        print("Step 4: Verifying book exists...")
        search_results = await client.search_book(title=BOOK_DATA["title"])

        if search_results:
            print(f"✓ Found {len(search_results)} result(s) in search")
            for book in search_results[:3]:
                print(f"  - ID {book.id}: {book.title} by {book.author}")
        else:
            print("⚠ Book not found in search (may need time to index)")

        print()
        return 0

    except Exception as e:
        print()
        print("=" * 70)
        print(f"✗✗✗ FAILED: {type(e).__name__}")
        print("=" * 70)
        print(f"Error: {e}")
        print()

        # If ISBN causes issues, try without it
        if "isbn" in str(e).lower() or "Error posting status" in str(e):
            print("ISBN may be causing issues. Trying without ISBN/ASIN...")
            try:
                book_id = await client.create_book_from_metadata(
                    title=BOOK_DATA["title"],
                    author=BOOK_DATA["author"],
                )
                print(f"✓ SUCCESS without ISBN! Book ID: {book_id}")
                print(f"View at: http://127.0.0.1:8081/book/{book_id}")
                return 0
            except Exception as e2:
                print(f"✗ Also failed without ISBN: {e2}")
                return 1

        return 1

    finally:
        await session.close()
        print("Session closed.")


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

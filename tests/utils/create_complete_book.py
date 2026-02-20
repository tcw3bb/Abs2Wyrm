#!/usr/bin/env python3
"""
Create a fully detailed book on BookWyrm with complete metadata.

Uses "The Hobbit" by J.R.R. Tolkien with all available metadata fields.
"""

import asyncio
import sys

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Complete book metadata: The Hobbit by J.R.R. Tolkien
BOOK_DATA = {
    "title": "The Hobbit",
    "subtitle": "or There and Back Again",
    "author": "J.R.R. Tolkien",
    "isbn": "9780547928227",  # ISBN-13 for Del Rey edition
    "asin": "B0079KT81G",  # Amazon ASIN
    "description": (
        "Bilbo Baggins is a hobbit who enjoys a comfortable, unambitious life, "
        "rarely traveling any farther than his pantry or cellar. But his contentment "
        "is disturbed when the wizard Gandalf and a company of dwarves arrive on his "
        "doorstep one day to whisk him away on an adventure. They have launched a plot "
        "to raid the treasure hoard guarded by Smaug the Magnificent, a large and very "
        "dangerous dragon. Bilbo reluctantly joins their quest, unaware that on his journey "
        "to the Lonely Mountain he will encounter both a magic ring and a frightening creature "
        "known as Gollum."
    ),
    "series": "Middle-earth Universe",
    "series_number": "0",  # Prequel to Lord of the Rings
    "pages": 366,
    "physical_format": "Paperback",
    "publishers": "Del Rey",
    "published_date": "2012-09-18",  # This edition's publication date
    "languages": "English",
}


async def main():
    """Create a book with complete metadata."""
    print("=" * 80)
    print("Creating Complete Book on BookWyrm: The Hobbit (Full Metadata)")
    print("=" * 80)
    print()

    session = BookWyrmSession("http://localhost:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    try:
        print("Step 1: Logging in...")
        await session.login()
        print("✓ Logged in successfully")
        print()

        print("Step 2: Book metadata to be created:")
        print(f"  Title:        {BOOK_DATA['title']}")
        print(f"  Subtitle:     {BOOK_DATA['subtitle']}")
        print(f"  Author:       {BOOK_DATA['author']}")
        print(f"  Series:       {BOOK_DATA['series']} #{BOOK_DATA['series_number']}")
        print(f"  ISBN:         {BOOK_DATA['isbn']}")
        print(f"  ASIN:         {BOOK_DATA['asin']}")
        print(f"  Format:       {BOOK_DATA['physical_format']}")
        print(f"  Pages:        {BOOK_DATA['pages']}")
        print(f"  Publisher:    {BOOK_DATA['publishers']}")
        print(f"  Published:    {BOOK_DATA['published_date']}")
        print(f"  Language:     {BOOK_DATA['languages']}")
        print(f"  Description:  {BOOK_DATA['description'][:70]}...")
        print()

        print("Step 3: Creating book with full metadata...")
        book_id = await client.create_book_from_metadata(
            title=BOOK_DATA["title"],
            subtitle=BOOK_DATA["subtitle"],
            author=BOOK_DATA["author"],
            isbn=BOOK_DATA["isbn"],
            asin=BOOK_DATA["asin"],
            description=BOOK_DATA["description"],
            series=BOOK_DATA["series"],
            series_number=BOOK_DATA["series_number"],
            pages=BOOK_DATA["pages"],
            physical_format=BOOK_DATA["physical_format"],
            publishers=BOOK_DATA["publishers"],
            published_date=BOOK_DATA["published_date"],
            languages=BOOK_DATA["languages"],
        )

        print()
        print("=" * 80)
        print(f"✓✓✓ SUCCESS! Book created with ID: {book_id}")
        print("=" * 80)
        print()
        print(f"View the book at: http://localhost:8081/book/{book_id}")
        print()
        print("Expected to see:")
        print("  ✓ Title and subtitle")
        print("  ✓ Author name")
        print("  ✓ Series information")
        print("  ✓ Full description")
        print("  ✓ Format (Paperback)")
        print("  ✓ Page count (366)")
        print("  ✓ Publisher name")
        print("  ✓ Publication date")
        print("  ✓ ISBN-13")
        print("  ✓ ASIN")
        print("  ✓ Language")
        print()

        # Verify it exists
        print("Step 4: Verifying book in search...")
        search_results = await client.search_book(title=BOOK_DATA["title"])

        if search_results:
            print(f"✓ Found {len(search_results)} result(s)")
            for book in search_results[:3]:
                print(f"  - ID {book.id}: {book.title} by {book.author}")
        else:
            print("⚠ Book not found in search (may need time to index)")

        print()
        return 0

    except Exception as e:
        print()
        print("=" * 80)
        print(f"✗✗✗ FAILED: {type(e).__name__}")
        print("=" * 80)
        print(f"Error: {e}")
        import traceback

        traceback.print_exc()
        return 1

    finally:
        await session.close()
        print("Session closed.")


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

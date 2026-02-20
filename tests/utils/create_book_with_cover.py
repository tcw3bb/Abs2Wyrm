#!/usr/bin/env python3
"""
Create a book with cover image on BookWyrm.

Downloads The Hobbit cover image and uploads it to BookWyrm.
"""

import asyncio
import sys

import aiohttp

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Book metadata with cover image URL
BOOK_DATA = {
    "title": "The Lord of the Rings",
    "subtitle": "The Fellowship of the Ring",
    "author": "J.R.R. Tolkien",
    "isbn": "9780544003415",
    "description": (
        "One Ring to rule them all, One Ring to find them, One Ring to bring them all "
        "and in the darkness bind them. In ancient times the Rings of Power were crafted "
        "by the Elven-smiths, and Sauron, the Dark Lord, forged the One Ring, filling it "
        "with his own power so that he could rule all others. But the One Ring was taken "
        "from him, and though he sought it throughout Middle-earth, it remained lost to him. "
        "After many ages it fell into the hands of Bilbo Baggins, as told in The Hobbit."
    ),
    "series": "The Lord of the Rings",
    "series_number": "1",
    "pages": 398,
    "physical_format": "Paperback",
    "publishers": "Mariner Books",
    "published_date": "2012-08-14",
    "languages": "English",
    # Public domain cover image URL (book cover from Open Library)
    "cover_url": "https://covers.openlibrary.org/b/id/8739161-L.jpg",
}


async def download_cover_image(url: str) -> tuple[bytes, str]:
    """Download cover image from URL.

    Returns:
        Tuple of (image_bytes, content_type)
    """
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "image/jpeg")
            image_bytes = await response.read()
            return image_bytes, content_type


async def main():
    """Create a book with cover image."""
    print("=" * 80)
    print("Creating Book with Cover Image: The Fellowship of the Ring")
    print("=" * 80)
    print()

    session = BookWyrmSession("http://localhost:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    try:
        print("Step 1: Logging in...")
        await session.login()
        print("✓ Logged in successfully")
        print()

        print("Step 2: Downloading cover image...")
        print(f"  URL: {BOOK_DATA['cover_url']}")
        cover_bytes, content_type = await download_cover_image(BOOK_DATA["cover_url"])
        print(f"✓ Downloaded {len(cover_bytes)} bytes ({content_type})")
        print()

        print("Step 3: Book metadata:")
        print(f"  Title:        {BOOK_DATA['title']}")
        print(f"  Subtitle:     {BOOK_DATA['subtitle']}")
        print(f"  Author:       {BOOK_DATA['author']}")
        print(f"  Series:       {BOOK_DATA['series']} #{BOOK_DATA['series_number']}")
        print(f"  ISBN:         {BOOK_DATA['isbn']}")
        print(f"  Format:       {BOOK_DATA['physical_format']}")
        print(f"  Pages:        {BOOK_DATA['pages']}")
        print(f"  Publisher:    {BOOK_DATA['publishers']}")
        print(f"  Published:    {BOOK_DATA['published_date']}")
        print(f"  Language:     {BOOK_DATA['languages']}")
        print(f"  Cover:        ✓ {len(cover_bytes)} bytes")
        print()

        print("Step 4: Creating book with cover image...")
        book_id = await client.create_book_from_metadata(
            title=BOOK_DATA["title"],
            subtitle=BOOK_DATA["subtitle"],
            author=BOOK_DATA["author"],
            isbn=BOOK_DATA["isbn"],
            description=BOOK_DATA["description"],
            series=BOOK_DATA["series"],
            series_number=BOOK_DATA["series_number"],
            pages=BOOK_DATA["pages"],
            physical_format=BOOK_DATA["physical_format"],
            publishers=BOOK_DATA["publishers"],
            published_date=BOOK_DATA["published_date"],
            languages=BOOK_DATA["languages"],
            cover_image_bytes=cover_bytes,
            cover_image_filename="fellowship-cover.jpg",
            cover_image_content_type=content_type,
        )

        print()
        print("=" * 80)
        print(f"✓✓✓ SUCCESS! Book created with ID: {book_id}")
        print("=" * 80)
        print()
        print(f"View the book at: http://localhost:8081/book/{book_id}")
        print()
        print("Expected to see:")
        print("  ✓ Cover image displayed")
        print("  ✓ Title and subtitle")
        print("  ✓ Author name")
        print("  ✓ Series information")
        print("  ✓ Full description")
        print("  ✓ Format (Paperback)")
        print("  ✓ Page count (398)")
        print("  ✓ Publisher name")
        print("  ✓ Publication date")
        print("  ✓ ISBN-13")
        print("  ✓ Language")
        print()

        # Verify it exists
        print("Step 5: Verifying book in search...")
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

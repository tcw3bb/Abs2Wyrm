#!/usr/bin/env python3
"""
Create a book with correct cover image on BookWyrm.

Uses correct ISBN-based cover lookup for The Fellowship of the Ring.
"""

import asyncio
import sys

import aiohttp

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Book metadata - using ISBN for accurate cover lookup
BOOK_DATA = {
    "title": "The Fellowship of the Ring",
    "subtitle": "Being the First Part of The Lord of the Rings",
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
}


async def download_cover_by_isbn(isbn: str) -> tuple[bytes | None, str]:
    """Download cover image using ISBN from Open Library.

    Args:
        isbn: ISBN-13 or ISBN-10

    Returns:
        Tuple of (image_bytes, content_type) or (None, '') if not found
    """
    # Try Open Library ISBN lookup
    url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, allow_redirects=True) as response:
                if response.status == 200:
                    content_type = response.headers.get("Content-Type", "image/jpeg")
                    image_bytes = await response.read()

                    # Open Library returns a small placeholder image if ISBN not found
                    # Check if we got a real cover (> 5KB)
                    if len(image_bytes) > 5000:
                        return image_bytes, content_type
                    print(
                        f"  ⚠ ISBN {isbn} not found in Open Library (got placeholder)"
                    )
                    return None, ""
                print(f"  ⚠ Cover lookup failed: HTTP {response.status}")
                return None, ""
        except Exception as e:
            print(f"  ⚠ Cover download error: {e}")
            return None, ""


async def main():
    """Create a book with correct cover image."""
    print("=" * 80)
    print("Creating Book with Correct Cover: The Fellowship of the Ring")
    print("=" * 80)
    print()

    session = BookWyrmSession("http://localhost:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    try:
        print("Step 1: Logging in...")
        await session.login()
        print("✓ Logged in successfully")
        print()

        print("Step 2: Looking up cover image by ISBN...")
        print(f"  ISBN: {BOOK_DATA['isbn']}")
        cover_bytes, content_type = await download_cover_by_isbn(BOOK_DATA["isbn"])

        if cover_bytes:
            print(f"✓ Downloaded {len(cover_bytes)} bytes ({content_type})")
        else:
            print("⚠ Could not find cover, will create book without image")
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
        if cover_bytes:
            print(f"  Cover:        ✓ {len(cover_bytes)} bytes")
        else:
            print("  Cover:        ✗ Not found")
        print()

        print("Step 4: Creating book...")

        # Create kwargs dict
        kwargs = {
            "title": BOOK_DATA["title"],
            "subtitle": BOOK_DATA["subtitle"],
            "author": BOOK_DATA["author"],
            "isbn": BOOK_DATA["isbn"],
            "description": BOOK_DATA["description"],
            "series": BOOK_DATA["series"],
            "series_number": BOOK_DATA["series_number"],
            "pages": BOOK_DATA["pages"],
            "physical_format": BOOK_DATA["physical_format"],
            "publishers": BOOK_DATA["publishers"],
            "published_date": BOOK_DATA["published_date"],
            "languages": BOOK_DATA["languages"],
        }

        # Add cover if we got it
        if cover_bytes:
            kwargs["cover_image_bytes"] = cover_bytes
            kwargs["cover_image_filename"] = "fellowship-cover.jpg"
            kwargs["cover_image_content_type"] = content_type

        book_id = await client.create_book_from_metadata(**kwargs)

        print()
        print("=" * 80)
        print(f"✓✓✓ SUCCESS! Book created with ID: {book_id}")
        print("=" * 80)
        print()
        print(f"View the book at: http://localhost:8081/book/{book_id}")
        print()

        if cover_bytes:
            print("The book should display with:")
            print("  ✓ Correct cover image for this ISBN")
        else:
            print("The book was created without a cover image.")
            print("Note: You can manually upload a cover on the BookWyrm edit page.")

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

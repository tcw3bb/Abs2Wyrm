#!/usr/bin/env python3
"""
Create the 3 missing books from ABS sync logs.

These books are attempting to sync but don't exist in BookWyrm yet:
1. Defiance of the Fall 15 by TheFirstDefier
2. The Path of Ascension 7 by C. Mantis
3. Leviathan Wakes by James S. A. Corey
"""

import asyncio
import sys

import aiohttp

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Book metadata from ABS sync logs
MISSING_BOOKS = [
    {
        "title": "Defiance of the Fall 15",
        "subtitle": "A LitRPG Adventure",
        "author": "TheFirstDefier",
        "asin": "B0FBMNTKGW",
        "description": (
            "The fifteenth book in the Defiance of the Fall series. "
            "Zac Piker continues his journey through the multiverse, facing new "
            "challenges and growing stronger as he fights to protect Earth and his "
            "loved ones from the dangers of the System."
        ),
        "series": "Defiance of the Fall",
        "series_number": "15",
        "physical_format": "AudiobookFormat",
        "languages": "English",
    },
    {
        "title": "The Path of Ascension 7",
        "subtitle": "A LitRPG Adventure",
        "author": "C. Mantis",
        "asin": "B0DCKGQG4K",
        "description": (
            "Book 7 in The Path of Ascension series. "
            "Matt and Liz continue their cultivation journey through the Tiers, "
            "facing ever-greater challenges and growing in power as they ascend "
            "through the ranks of the Empire."
        ),
        "series": "The Path of Ascension",
        "series_number": "7",
        "physical_format": "AudiobookFormat",
        "languages": "English",
    },
    {
        "title": "Leviathan Wakes",
        "subtitle": "Book 1 of the Expanse",
        "author": "James S. A. Corey",
        "isbn": "9781405532839",
        "asin": "B00P9XDQFY",
        "description": (
            "Humanity has colonized the solar system - Mars, the Moon, the Asteroid Belt "
            "and beyond - but the stars are still out of our reach. Jim Holden is XO of an "
            "ice miner making runs from the rings of Saturn to the mining stations of the Belt. "
            "When he and his crew stumble upon a derelict ship, the Scopuli, they find themselves "
            "in possession of a secret they never wanted. A secret that someone is willing to kill "
            "for - and kill on a scale unfathomable to Jim and his crew."
        ),
        "series": "The Expanse",
        "series_number": "1",
        "pages": 592,
        "physical_format": "Paperback",
        "publishers": "Orbit",
        "published_date": "2012-05-01",
        "languages": "English",
        "cover_isbn": "9780316129084",  # Try this ISBN for cover
    },
]


async def download_cover_by_isbn(isbn: str) -> tuple[bytes | None, str]:
    """Download cover image using ISBN from Open Library."""
    url = f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, allow_redirects=True) as response:
                if response.status == 200:
                    content_type = response.headers.get("Content-Type", "image/jpeg")
                    image_bytes = await response.read()

                    # Check if we got a real cover (> 5KB)
                    if len(image_bytes) > 5000:
                        return image_bytes, content_type
                    return None, ""
                return None, ""
        except Exception as e:
            print(f"  ⚠ Cover download error: {e}")
            return None, ""


async def main():
    """Create all 3 missing books."""
    print("=" * 80)
    print("Creating 3 Missing Books from ABS Sync Logs")
    print("=" * 80)
    print()

    session = BookWyrmSession("http://localhost:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    created_books = []

    try:
        print("Step 1: Logging in...")
        await session.login()
        print("✓ Logged in successfully")
        print()

        for i, book_data in enumerate(MISSING_BOOKS, 1):
            print("=" * 80)
            print(f"Creating Book {i}/3: {book_data['title']}")
            print("=" * 80)
            print()

            # Try to download cover if ISBN available
            cover_bytes = None
            content_type = None
            isbn_for_cover = book_data.get("cover_isbn") or book_data.get("isbn")

            if isbn_for_cover:
                print(f"  Looking up cover by ISBN: {isbn_for_cover}")
                cover_bytes, content_type = await download_cover_by_isbn(isbn_for_cover)
                if cover_bytes:
                    print(f"  ✓ Downloaded cover: {len(cover_bytes)} bytes")
                else:
                    print("  ⚠ No cover found")

            print()
            print("  Book metadata:")
            print(f"    Title:        {book_data['title']}")
            if book_data.get("subtitle"):
                print(f"    Subtitle:     {book_data['subtitle']}")
            print(f"    Author:       {book_data['author']}")
            if book_data.get("series"):
                print(
                    f"    Series:       {book_data['series']} #{book_data['series_number']}"
                )
            if book_data.get("isbn"):
                print(f"    ISBN:         {book_data['isbn']}")
            if book_data.get("asin"):
                print(f"    ASIN:         {book_data['asin']}")
            print(f"    Format:       {book_data['physical_format']}")
            if book_data.get("pages"):
                print(f"    Pages:        {book_data['pages']}")
            if book_data.get("publishers"):
                print(f"    Publisher:    {book_data['publishers']}")
            if book_data.get("published_date"):
                print(f"    Published:    {book_data['published_date']}")
            print(f"    Language:     {book_data['languages']}")
            if cover_bytes:
                print(f"    Cover:        ✓ {len(cover_bytes)} bytes")
            print()

            print("  Creating book...")

            # Build kwargs
            kwargs = {
                "title": book_data["title"],
                "author": book_data["author"],
                "description": book_data["description"],
                "physical_format": book_data["physical_format"],
                "languages": book_data["languages"],
            }

            # Add optional fields
            if book_data.get("subtitle"):
                kwargs["subtitle"] = book_data["subtitle"]
            if book_data.get("series"):
                kwargs["series"] = book_data["series"]
                kwargs["series_number"] = book_data["series_number"]
            if book_data.get("isbn"):
                kwargs["isbn"] = book_data["isbn"]
            if book_data.get("asin"):
                kwargs["asin"] = book_data["asin"]
            if book_data.get("pages"):
                kwargs["pages"] = book_data["pages"]
            if book_data.get("publishers"):
                kwargs["publishers"] = book_data["publishers"]
            if book_data.get("published_date"):
                kwargs["published_date"] = book_data["published_date"]

            # Add cover if available
            if cover_bytes:
                kwargs["cover_image_bytes"] = cover_bytes
                kwargs["cover_image_filename"] = (
                    f"{book_data['title'].replace(' ', '-')}-cover.jpg"
                )
                kwargs["cover_image_content_type"] = content_type

            try:
                book_id = await client.create_book_from_metadata(**kwargs)
                print(f"  ✓✓✓ SUCCESS! Book created with ID: {book_id}")
                print(f"  View at: http://localhost:8081/book/{book_id}")
                created_books.append((book_data["title"], book_id))
            except Exception as e:
                print(f"  ✗✗✗ FAILED: {type(e).__name__}: {e}")
                created_books.append((book_data["title"], None))

            print()

            # Brief pause between books
            if i < len(MISSING_BOOKS):
                await asyncio.sleep(1)

        print()
        print("=" * 80)
        print("SUMMARY")
        print("=" * 80)
        for title, book_id in created_books:
            if book_id:
                print(f"  ✓ {title}: ID {book_id}")
            else:
                print(f"  ✗ {title}: FAILED")

        print()
        success_count = sum(1 for _, book_id in created_books if book_id)
        print(f"Successfully created {success_count}/{len(MISSING_BOOKS)} books")
        print()

        return 0 if success_count == len(MISSING_BOOKS) else 1

    except Exception as e:
        print()
        print("=" * 80)
        print(f"✗✗✗ OVERALL FAILURE: {type(e).__name__}")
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

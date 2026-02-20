#!/usr/bin/env python3
"""
Recreate the 2 audiobooks with complete metadata from ABS including covers
"""

import asyncio
import os
import sys
from pathlib import Path

import aiohttp
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def download_cover(url: str, token: str) -> tuple[bytes, str]:
    """Download cover image from ABS"""
    async with aiohttp.ClientSession() as session:
        headers = {"Authorization": f"Bearer {token}"}
        async with session.get(url, headers=headers) as resp:
            if resp.status == 200:
                content = await resp.read()
                content_type = resp.headers.get("Content-Type", "image/jpeg")
                return content, content_type
            raise Exception(f"Failed to download cover: {resp.status}")


async def main():
    """Recreate books with complete metadata"""

    abs_url = os.getenv("ABS_URL")
    abs_token = os.getenv("DEFAULT_USER_ABS_API_KEY")

    # Initialize BookWyrm session
    session = BookWyrmSession(
        domain="http://localhost:8081", username="absadmin", password="TestPass123"
    )

    await session.login()
    print("✓ Logged in to BookWyrm\n")

    client = BookWyrmClient(session=session)

    # Book 1: Defiance of the Fall 15
    print("=" * 80)
    print("Creating Defiance of the Fall 15 with complete metadata...")
    print("=" * 80)

    # Download cover
    cover1_url = f"{abs_url}/api/items/a3269e5c-4f1d-45df-ac2a-9e6c703d7b5d/cover"
    cover1_bytes, cover1_type = await download_cover(cover1_url, abs_token)
    print(f"✓ Downloaded cover ({len(cover1_bytes)} bytes, {cover1_type})")

    description1 = """Book 15 of the hit Defiance of the Fall LitRPG Series.

About the Series: Jump into an apocalypse story that merges LitRPG elements with eastern cultivation. Class systems, skill systems, endless choices for progression, it has everything fans of the genre love. Explore a vast universe full of mystery, adventure, danger and even aliens; where even a random passer-by might hold the power of a god. Follow Zac as he struggles to survive the apocalypse, carve out a place for himself and his family, and find answers to what the hell is really going on."""

    book1_id = await client.create_book_from_metadata(
        title="Defiance of the Fall 15",
        subtitle="A LitRPG Adventure",
        author="TheFirstDefier, JF Brink",
        asin="B0FBMNTKGW",
        description=description1,
        physical_format="AudiobookFormat",
        publishers="Aethon Audio",
        published_date="2025",
        languages="English",
        series="Defiance of the Fall",
        series_number="15",
        cover_image_bytes=cover1_bytes,
        cover_image_filename="cover.jpg",
        cover_image_content_type=cover1_type,
    )

    if book1_id:
        print(f"✓ Created Defiance of the Fall 15 - Book ID: {book1_id}")
        print(f"  View at: http://localhost:8081/book/{book1_id}")
        print("  Metadata: English, Aethon Audio (2025), Series #15")
        print("  Cover: ✓ Uploaded")
    else:
        print("✗ Failed to create book")

    print()

    # Book 2: The Path of Ascension 7
    print("=" * 80)
    print("Creating The Path of Ascension 7 with complete metadata...")
    print("=" * 80)

    # Download cover
    cover2_url = f"{abs_url}/api/items/208274b5-6886-4bdd-adb3-4f864874e7fd/cover"
    cover2_bytes, cover2_type = await download_cover(cover2_url, abs_token)
    print(f"✓ Downloaded cover ({len(cover2_bytes)} bytes, {cover2_type})")

    description2 = """Deep inside Minkalla's depths Matt, Liz, Aster, and Susanne just fought one of the strongest monsters they have ever encountered. But their delve isn't over yet.

Three floors remain and each promises to push them past their perceived limits.

There is no escape. There is no higher Tier to get them out of trouble.

The only things they can rely on are themselves and the rest of the party.

Don't miss Book 7 of this action-packed fantasy adventure that blends everything LitRPG fans love with a unique cultivation magic system. With over 500 million views on Royal Road, this is one of the hottest series available."""

    book2_id = await client.create_book_from_metadata(
        title="The Path of Ascension 7",
        subtitle="A LitRPG Adventure",
        author="C. Mantis",
        asin="B0DCKGQG4K",
        description=description2,
        physical_format="AudiobookFormat",
        publishers="Aethon Audio",
        published_date="2024",
        languages="English",
        series="The Path of Ascension",
        series_number="7",
        cover_image_bytes=cover2_bytes,
        cover_image_filename="cover.jpg",
        cover_image_content_type=cover2_type,
    )

    if book2_id:
        print(f"✓ Created The Path of Ascension 7 - Book ID: {book2_id}")
        print(f"  View at: http://localhost:8081/book/{book2_id}")
        print("  Metadata: English, Aethon Audio (2024), Series #7")
        print("  Cover: ✓ Uploaded")
    else:
        print("✗ Failed to create book")

    await session.close()

    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print("Both audiobooks have been recreated with:")
    print("  ✓ Complete descriptions from ABS")
    print("  ✓ Publisher information (Aethon Audio)")
    print("  ✓ Language (English)")
    print("  ✓ Published year")
    print("  ✓ Series information with sequence numbers")
    print("  ✓ Cover images downloaded from ABS")
    print("  ✓ Correct AudiobookFormat type")


if __name__ == "__main__":
    asyncio.run(main())

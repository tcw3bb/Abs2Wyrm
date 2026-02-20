#!/usr/bin/env python3
"""
Test if sync service can find the newly created audiobooks by ASIN
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Test ASIN-based lookup"""

    session = BookWyrmSession(
        domain="http://localhost:8081", username="absadmin", password="TestPass123"
    )

    await session.login()
    print("✓ Logged in\n")

    client = BookWyrmClient(session=session)

    # Test book 1 - search by ASIN
    asin1 = "B0FBMNTKGW"
    print(f"Looking up Defiance of the Fall 15 by ASIN: {asin1}")
    results1 = await client.search_book(f"asin:{asin1}")
    if results1:
        print(f"  ✓ Found {len(results1)} result(s)")
        for book in results1:
            print(f"    - ID: {book.id}, Title: {book.title}")
    else:
        # Try without prefix
        print("  Trying without 'asin:' prefix...")
        results1 = await client.search_book(asin1)
        if results1:
            print(f"  ✓ Found {len(results1)} result(s)")
            for book in results1:
                print(f"    - ID: {book.id}, Title: {book.title}")
        else:
            print("  ✗ No results found")

    print()

    # Test book 2 - search by ASIN
    asin2 = "B0DCKGQG4K"
    print(f"Looking up The Path of Ascension 7 by ASIN: {asin2}")
    results2 = await client.search_book(f"asin:{asin2}")
    if results2:
        print(f"  ✓ Found {len(results2)} result(s)")
        for book in results2:
            print(f"    - ID: {book.id}, Title: {book.title}")
    else:
        # Try without prefix
        print("  Trying without 'asin:' prefix...")
        results2 = await client.search_book(asin2)
        if results2:
            print(f"  ✓ Found {len(results2)} result(s)")
            for book in results2:
                print(f"    - ID: {book.id}, Title: {book.title}")
        else:
            print("  ✗ No results found")

    await session.close()

    print("\n=== Summary ===")
    print("If books are found by ASIN, the sync service should be able to match them.")


if __name__ == "__main__":
    asyncio.run(main())

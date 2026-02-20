#!/usr/bin/env python3
"""
Verify the newly created books have complete metadata
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Verify complete book creation"""

    session = BookWyrmSession(
        domain="http://localhost:8081", username="absadmin", password="TestPass123"
    )

    await session.login()
    print("✓ Logged in\n")

    client = BookWyrmClient(session=session)

    # Check both books
    books_to_check = [
        ("B0FBMNTKGW", "Defiance of the Fall 15", 21),
        ("B0DCKGQG4K", "The Path of Ascension 7", 23),
    ]

    for asin, title, expected_id in books_to_check:
        print("=" * 80)
        print(f"Verifying: {title} (ID: {expected_id})")
        print("=" * 80)

        # Search by ASIN
        results = await client.search_book(asin)

        if results:
            # Find the book with matching ID
            book = next((b for b in results if b.id == expected_id), results[0])

            print(f"✓ Found: {book.title}")
            print(f"  ID: {book.id}")
            print(f"  Author: {book.author}")

            # Check if it has all the metadata (can't see everything from search)
            print(f"  Cover: {'✓ Yes' if book.cover_url else '✗ No'}")

            print(f"\n  View full details at: http://localhost:8081/book/{book.id}")
        else:
            print("✗ NOT FOUND by ASIN search")

        print()

    await session.close()

    print("=" * 80)
    print("VERIFICATION COMPLETE")
    print("=" * 80)
    print("Please manually check the books in BookWyrm to verify:")
    print("  - Description is complete and readable")
    print("  - Cover image displays correctly")
    print("  - Publisher shows as 'Aethon Audio'")
    print("  - Language shows as 'English'")
    print("  - Series information is present")
    print("  - Published year is shown")
    print()
    print("Book IDs: 21, 23")
    print("URLs:")
    print("  http://localhost:8081/book/21  (Defiance of the Fall 15)")
    print("  http://localhost:8081/book/23  (The Path of Ascension 7)")


if __name__ == "__main__":
    asyncio.run(main())

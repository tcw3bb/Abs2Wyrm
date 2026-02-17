#!/usr/bin/env python3
"""
Diagnostic script to check if ISBN lookup returns Work or Edition IDs.
"""

import asyncio
import sys
sys.path.insert(0, '.')

from src.bookwyrm.session import BookWyrmSession
from src.bookwyrm.client import BookWyrmClient


async def test_book_id_type():
    """Check what type of book ID we get from ISBN lookup."""

    print("Testing Book ID Type (Work vs Edition)")
    print("=" * 70)

    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    async with BookWyrmSession(domain=domain, username=username, password=password) as session:
        await session.login()
        print("✓ Authenticated to BookWyrm\n")

        client = BookWyrmClient(session)

        # Test with Dune ISBN
        isbn = "9780441013593"
        print(f"Looking up ISBN: {isbn}")

        book = await client.get_book_by_isbn(isbn)

        if book:
            print(f"\nBook found:")
            print(f"  ID: {book.id}")
            print(f"  Title: {book.title}")
            print(f"  Author: {book.author}")

            # Try to fetch the book details to see its type
            import aiohttp
            url = f"https://{domain}/book/{book.id}.json"
            print(f"\nFetching book details from: {url}")

            async with session._session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    book_type = data.get("type", "Unknown")
                    print(f"\nBook Type: {book_type}")

                    if book_type == "Work":
                        print("\n⚠️  PROBLEM IDENTIFIED:")
                        print("   ISBN lookup returned a Work ID, not an Edition ID!")
                        print("   Reading status endpoints require Edition IDs.")

                        # Check if there are editions
                        editions = data.get("editions", [])
                        if editions:
                            print(f"\n   Available Editions: {len(editions)}")
                            for i, edition_url in enumerate(editions[:3], 1):
                                print(f"     {i}. {edition_url}")

                                # Extract edition ID
                                if isinstance(edition_url, str):
                                    parts = edition_url.rstrip("/").split("/")
                                    if parts:
                                        edition_id = parts[-1]
                                        print(f"        Edition ID: {edition_id}")
                        else:
                            print("   No editions found (unexpected)")

                    elif book_type == "Edition":
                        print("\n✓ Correct: ISBN lookup returned an Edition ID")
                        print("  This should work with reading status endpoints.")

                    else:
                        print(f"\n⚠️  Unknown book type: {book_type}")

                else:
                    print(f"\n❌ Failed to fetch book details: {response.status}")
        else:
            print("❌ Book not found")


if __name__ == "__main__":
    asyncio.run(test_book_id_type())

#!/usr/bin/env python3
"""
Verify the created books exist in BookWyrm
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Verify books by searching for them"""

    session = BookWyrmSession(
        domain="http://localhost:8081", username="absadmin", password="TestPass123"
    )

    await session.login()
    print("✓ Logged in\n")

    client = BookWyrmClient(session=session)

    # Search for book 1
    print("Searching for 'Defiance of the Fall 15'...")
    results1 = await client.search_book("Defiance of the Fall 15")
    if results1:
        print(f"  Found {len(results1)} result(s)")
        for book in results1[:2]:
            print(f"  - ID: {book.id}, Title: {book.title}")
    else:
        print("  No results found")

    print()

    # Search for book 2
    print("Searching for 'The Path of Ascension 7'...")
    results2 = await client.search_book("The Path of Ascension 7")
    if results2:
        print(f"  Found {len(results2)} result(s)")
        for book in results2[:2]:
            print(f"  - ID: {book.id}, Title: {book.title}")
    else:
        print("  No results found")

    await session.close()


if __name__ == "__main__":
    asyncio.run(main())

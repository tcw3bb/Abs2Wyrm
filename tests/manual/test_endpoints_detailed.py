#!/usr/bin/env python3
"""
Detailed test of BookWyrm reading-status endpoints.
"""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def test_endpoints():
    """Test each endpoint individually."""

    print("Testing BookWyrm Reading-Status Endpoints")
    print("=" * 70)

    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    book_id = 8069  # Dune (Edition)

    async with BookWyrmSession(
        domain=domain, username=username, password=password
    ) as session:
        await session.login()
        print("✓ Authenticated to BookWyrm\n")

        client = BookWyrmClient(session)

        # Test 1: Add to shelf (start reading)
        print("Test 1: Add book to 'reading' shelf")
        print("-" * 70)
        try:
            await client.add_to_shelf(book_id, "reading")
            print("✅ SUCCESS: Book added to reading shelf\n")
        except Exception as e:
            print(f"❌ FAILED: {e}\n")

        # Test 2: Update progress to 25%
        print("Test 2: Update progress to 25%")
        print("-" * 70)
        try:
            await client.update_progress(book_id, 25)
            print("✅ SUCCESS: Progress updated to 25%\n")
        except Exception as e:
            print(f"❌ FAILED: {e}\n")

        # Test 3: Update progress to 50%
        print("Test 3: Update progress to 50%")
        print("-" * 70)
        try:
            await client.update_progress(book_id, 50)
            print("✅ SUCCESS: Progress updated to 50%\n")
        except Exception as e:
            print(f"❌ FAILED: {e}\n")

        # Test 4: Mark as finished
        print("Test 4: Mark book as finished")
        print("-" * 70)
        try:
            await client.mark_finished(book_id)
            print("✅ SUCCESS: Book marked as finished\n")
        except Exception as e:
            print(f"❌ FAILED: {e}\n")

        print("=" * 70)
        print("Tests complete!")


if __name__ == "__main__":
    asyncio.run(test_endpoints())

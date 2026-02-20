#!/usr/bin/env python3
"""Simple book creation test."""

import asyncio
import sys
from datetime import datetime

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Create one book."""
    session = BookWyrmSession("http://127.0.0.1:8081", "absadmin", "TestPass123")
    client = BookWyrmClient(session=session)

    try:
        await session.login()
        print("✓ Logged in")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        book_id = await client.create_book_from_metadata(
            title=f"Simple Test {timestamp}",
            author="Simple Author",
        )
        print(f"✓ Book created with ID {book_id}")

    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(main())

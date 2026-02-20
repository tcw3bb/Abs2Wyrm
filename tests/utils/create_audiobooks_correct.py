#!/usr/bin/env python3
"""
Create audiobooks with correct format value: AudiobookFormat
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Create the 2 missing audiobooks with correct format"""

    # Initialize session for local BookWyrm
    session = BookWyrmSession(
        domain="http://localhost:8081", username="absadmin", password="TestPass123"
    )

    await session.login()
    print("✓ Logged in successfully\n")

    # Initialize client with session
    client = BookWyrmClient(session=session)

    # Book 1: Defiance of the Fall 15
    print("Creating: Defiance of the Fall 15...")
    book1 = await client.create_book_from_metadata(
        title="Defiance of the Fall 15: A LitRPG Adventure",
        author="TheFirstDefier",
        asin="B0FBMNTKGW",
        description="The fifteenth installment in the Defiance of the Fall LitRPG series.",
        physical_format="AudiobookFormat",  # CORRECT FORMAT!
        publishers="Podium Audio",
    )

    if book1:
        print(f"✓ Created Defiance of the Fall 15 - Book ID: {book1}")
        print(f"  View at: http://localhost:8081/book/{book1}\n")
    else:
        print("✗ Failed to create Defiance of the Fall 15\n")

    # Book 2: The Path of Ascension 7
    print("Creating: The Path of Ascension 7...")
    book2 = await client.create_book_from_metadata(
        title="The Path of Ascension 7: A LitRPG Adventure",
        author="C. Mantis",
        asin="B0DCKGQG4K",
        description="The seventh book in The Path of Ascension LitRPG series.",
        physical_format="AudiobookFormat",  # CORRECT FORMAT!
        publishers="Podium Audio",
    )

    if book2:
        print(f"✓ Created The Path of Ascension 7 - Book ID: {book2}")
        print(f"  View at: http://localhost:8081/book/{book2}\n")
    else:
        print("✗ Failed to create The Path of Ascension 7\n")

    await session.close()
    print("\n=== Summary ===")
    print("Created books should now be available in local BookWyrm")
    print("These books were missing from the live instance and causing sync failures")


if __name__ == "__main__":
    asyncio.run(main())

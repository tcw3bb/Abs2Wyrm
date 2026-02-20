#!/usr/bin/env python3
"""
Test script for BookWyrm book creation using the updated client.

This script tests the create_book_from_metadata() method against
a local BookWyrm instance to validate the two-step confirm flow.

Prerequisites:
- Local BookWyrm running at http://127.0.0.1:8081
- Admin user: absadmin / TestPass123
- Python virtual environment activated
"""

import asyncio
import logging
import sys
from datetime import datetime

# Add project root to path
sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)

# Configuration
BASE_URL = "http://127.0.0.1:8081"
USERNAME = "absadmin"
PASSWORD = "TestPass123"


async def test_book_creation():
    """Test the book creation flow."""
    logger.info("=" * 60)
    logger.info("BookWyrm Book Creation Test (Python Client)")
    logger.info("=" * 60)
    logger.info(f"Target: {BASE_URL}")
    logger.info(f"User: {USERNAME}")
    logger.info("")

    # Create session and client
    logger.info("Step 1: Creating BookWyrm session...")
    session = BookWyrmSession(
        base_url=BASE_URL,  # Full URL with http://
        username=USERNAME,
        password=PASSWORD,
    )

    client = BookWyrmClient(session=session)

    try:
        # Login
        logger.info("Step 2: Logging in...")
        await session.login()
        logger.info("✓ Login successful")
        logger.info("")

        # Create book with timestamp to ensure uniqueness
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        book_title = f"Python Test Book {timestamp}"
        book_author = "Python Test Author"

        logger.info("Step 3: Creating book...")
        logger.info(f"  Title: {book_title}")
        logger.info(f"  Author: {book_author}")

        book_id = await client.create_book_from_metadata(
            title=book_title,
            author=book_author,
            isbn="9781234567890",  # Fake ISBN for testing
        )

        logger.info("")
        logger.info("=" * 60)
        logger.info(f"✓ SUCCESS: Book created with ID {book_id}")
        logger.info("=" * 60)
        logger.info(f"Book URL: {BASE_URL}/book/{book_id}")
        logger.info("")

        # Verify book exists
        logger.info("Step 4: Verifying book exists...")
        search_results = await client.search_book(title=book_title)

        if any(book.id == book_id for book in search_results):
            logger.info("✓ Book found in search results")
        else:
            logger.warning(
                "⚠ Book not found in search results (may need indexing time)"
            )

        logger.info("")
        return 0

    except Exception as e:
        logger.error("=" * 60)
        logger.error(f"✗ FAILED: {type(e).__name__}: {e}")
        logger.error("=" * 60)
        logger.exception("Full traceback:")
        return 1

    finally:
        # Cleanup
        logger.info("Step 5: Cleaning up...")
        await session.close()
        logger.info("✓ Session closed")


def main():
    """Run the test."""
    exit_code = asyncio.run(test_book_creation())
    sys.exit(exit_code)


if __name__ == "__main__":
    main()

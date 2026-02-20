#!/usr/bin/env python3
"""
Side-by-side comparison: working debug script vs BookWyrmClient.

This script tests book creation using both approaches to identify
the difference causing CSRF failure.
"""

import asyncio
import logging
import sys
from datetime import datetime

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)

BASE_URL = "http://127.0.0.1:8081"
USERNAME = "absadmin"
PASSWORD = "TestPass123"


async def main():
    """Run both tests using the same session."""
    # Test 1: Direct POST
    logger.info("=" * 60)
    logger.info("TEST 1: Direct POST (working debug script approach)")
    logger.info("=" * 60)

    session = BookWyrmSession(BASE_URL, USERNAME, PASSWORD)

    try:
        await session.login()
        csrf = session.get_csrf_token()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        post_data = {
            "csrfmiddlewaretoken": csrf,
            "title": f"Direct Test {timestamp}",
            "add_author": "Direct Author",
        }

        logger.info("Posting directly to /create-book/")
        async with session._session.post(
            f"{BASE_URL}/create-book/",
            data=post_data,
            allow_redirects=False,
        ) as response:
            html = await response.text()

            if 'action="/create-book/confirm' in html:
                logger.info("✓✓✓ SUCCESS - Got confirm page!")
                result1 = True
            else:
                logger.error("✗ FAILED - Did not get confirm page")
                # Save for debugging
                with open("/tmp/direct_post_response.html", "w") as f:
                    f.write(html)
                logger.info("Saved response to /tmp/direct_post_response.html")
                result1 = False

        # Test 2: Via Client (using same session)
        logger.info("")
        logger.info("=" * 60)
        logger.info("TEST 2: Via BookWyrmClient (using same session)")
        logger.info("=" * 60)

        client = BookWyrmClient(session=session)

        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            logger.info("Creating book via client.create_book_from_metadata()")
            book_id = await client.create_book_from_metadata(
                title=f"Client Test {timestamp}",
                author="Client Author",
            )

            logger.info(f"✓✓✓ SUCCESS - Book created with ID {book_id}")
            result2 = True

        except Exception as e:
            logger.error(f"✗ FAILED - {type(e).__name__}: {e}")
            result2 = False

    finally:
        await session.close()

    logger.info("")
    logger.info("=" * 60)
    logger.info("COMPARISON RESULTS")
    logger.info("=" * 60)
    logger.info(f"Direct POST:      {'PASS ✓' if result1 else 'FAIL ✗'}")
    logger.info(f"Via Client:       {'PASS ✓' if result2 else 'FAIL ✗'}")
    logger.info("=" * 60)

    if result1 and not result2:
        logger.error(
            "Direct POST works but Client fails - need to compare implementation"
        )
    elif result1 and result2:
        logger.info("Both approaches work!")
    elif not result1 and not result2:
        logger.error("Both approaches fail - likely server/config issue")


if __name__ == "__main__":
    asyncio.run(main())

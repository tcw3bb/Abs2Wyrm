#!/usr/bin/env python3
"""
Debug script to test with trailing slash.
"""

import asyncio
import logging
import sys
from datetime import datetime

# Add project root to path
sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.session import BookWyrmSession

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)

BASE_URL = "http://127.0.0.1:8081"
USERNAME = "absadmin"
PASSWORD = "TestPass123"


async def test_trailing_slash():
    """Test with and without trailing slash."""
    session = BookWyrmSession(
        base_url=BASE_URL,
        username=USERNAME,
        password=PASSWORD,
    )

    try:
        await session.login()
        csrf_token = session.get_csrf_token()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Test WITH trailing slash
        logger.info("=" * 60)
        logger.info("Testing WITH trailing slash: /create-book/")
        logger.info("=" * 60)

        post_data = {
            "csrfmiddlewaretoken": csrf_token,
            "title": f"Slash Test Book {timestamp}",
            "add_author": "Slash Test Author",
        }

        async with session._session.post(
            f"{BASE_URL}/create-book/",  # WITH trailing slash
            data=post_data,
            allow_redirects=False,
        ) as response:
            logger.info(f"Status: {response.status}")
            html = await response.text()

            if "confirm_mode" in html or 'action="/create-book/confirm/"' in html:
                logger.info("✓ SUCCESS - Got confirm mode!")
            elif 'action="/create-book"' in html:
                logger.warning("⚠ Still at /create-book (not confirm)")

            # Check for actual form errors
            if '<ul class="errorlist">' in html:
                logger.error("Found form validation errors")
                # Extract error details
                import re

                errors = re.findall(r"<li>([^<]+)</li>", html)
                for err in errors[:5]:
                    logger.error(f"  - {err}")

    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(test_trailing_slash())

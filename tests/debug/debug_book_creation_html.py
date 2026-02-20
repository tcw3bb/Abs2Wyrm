#!/usr/bin/env python3
"""
Debug script to capture HTML responses during book creation flow.
Saves the HTML to files for inspection.
"""

import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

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


async def debug_create_flow():
    """Debug the book creation flow and save HTML responses."""
    logger.info("Creating session...")
    session = BookWyrmSession(
        base_url=BASE_URL,
        username=USERNAME,
        password=PASSWORD,
    )

    try:
        # Login
        logger.info("Logging in...")
        await session.login()
        logger.info("✓ Login successful")

        # Get CSRF token
        csrf_token = session.get_csrf_token()
        logger.info(f"CSRF token: {csrf_token[:20]}...")

        # Prepare book data
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        book_title = f"Debug Test Book {timestamp}"
        book_author = "Debug Test Author"

        # First POST - initial submission
        logger.info("Step 1: Initial POST to /create-book/")
        post_data = {
            "csrfmiddlewaretoken": csrf_token,
            "title": book_title,
            "add_author": book_author,
            "isbn_13": "9781234567890",
        }

        async with session._session.post(
            f"{BASE_URL}/create-book/",
            data=post_data,
            allow_redirects=False,
        ) as response:
            logger.info(f"Response status: {response.status}")
            logger.info(f"Response headers: {dict(response.headers)}")

            html = await response.text()

            # Save first response
            output_file = Path("/tmp/bookwyrm_step1_response.html")
            output_file.write_text(html)
            logger.info(f"✓ Saved step 1 HTML to {output_file} ({len(html)} bytes)")

            # Check for redirect
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location", "")
                logger.info(f"Got redirect to: {location}")
                return

            # Check for form action
            if 'action="/create-book/confirm/"' in html:
                logger.info("✓ Found confirm action URL in HTML")
            elif 'action="/create-book"' in html:
                logger.info("⚠ Still has /create-book action (not /confirm/)")

            # Look for error messages
            if "error" in html.lower():
                logger.warning("Found 'error' in HTML response")
                import re

                errors = re.findall(
                    r'class="[^"]*error[^"]*"[^>]*>([^<]+)', html, re.IGNORECASE
                )
                for err in errors[:5]:
                    logger.warning(f"  Error: {err.strip()}")

    finally:
        await session.close()
        logger.info("✓ Session closed")


if __name__ == "__main__":
    asyncio.run(debug_create_flow())

#!/usr/bin/env python3
"""
Test if we need to GET /create-book before POST.
"""

import asyncio
import logging
import sys
from datetime import datetime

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


async def test_with_get_first():
    """Test book creation after GET /create-book first."""
    session = BookWyrmSession(
        base_url=BASE_URL,
        username=USERNAME,
        password=PASSWORD,
    )

    try:
        await session.login()

        # Step 1: GET the create-book page first
        logger.info("Step 1: GET /create-book/ to get fresh CSRF")
        async with session._session.get(f"{BASE_URL}/create-book/") as response:
            logger.info(f"GET status: {response.status}")
            get_html = await response.text()

            # Extract CSRF from the page
            import re

            csrf_match = re.search(
                r'name="csrfmiddlewaretoken" value="([^"]+)"', get_html
            )
            if csrf_match:
                csrf_from_page = csrf_match.group(1)
                logger.info(f"CSRF from page: {csrf_from_page[:20]}...")
            else:
                csrf_from_page = session.get_csrf_token()
                logger.warning("No CSRF in page, using cookie")

        # Step 2: POST with the CSRF from the page
        logger.info("Step 2: POST to /create-book/ with page CSRF")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        post_data = {
            "csrfmiddlewaretoken": csrf_from_page,
            "title": f"GET First Test {timestamp}",
            "add_author": "GET First Author",
        }

        async with session._session.post(
            f"{BASE_URL}/create-book/",
            data=post_data,
            allow_redirects=False,
        ) as response:
            logger.info(f"POST status: {response.status}")
            html = await response.text()

            # Check for confirm mode
            if 'action="/create-book/confirm/"' in html:
                logger.info("✓✓✓ SUCCESS - Got /create-book/confirm/ action!")
            elif 'action="/create-book"' in html:
                logger.warning("Still at /create-book (not confirm)")

            # Check for CSRF error
            if "CSRF" in html or "forbidden" in html.lower():
                logger.error("CSRF/Forbidden error detected")

            # Check for form validation errors
            if '<ul class="errorlist">' in html:
                logger.error("Form validation errors found")
                errors = re.findall(r"<li>([^<]+)</li>", html)
                for err in errors[:5]:
                    logger.error(f"  - {err}")
            else:
                logger.info("No form validation errors")

            # Save for inspection
            with open("/tmp/bookwyrm_get_first_response.html", "w") as f:
                f.write(html)
            logger.info("Saved response to /tmp/bookwyrm_get_first_response.html")

    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(test_with_get_first())

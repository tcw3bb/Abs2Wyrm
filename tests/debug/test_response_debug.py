#!/usr/bin/env python3
"""Debug script to capture the confirm POST response."""

import asyncio
import logging
import sys

import pytest

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.session import BookWyrmSession

logging.basicConfig(level=logging.INFO, format="%(message)s")


@pytest.mark.manual
async def test():
    session = BookWyrmSession(
        base_url="http://127.0.0.1:8081", username="absadmin", password="TestPass123"
    )
    await session.login()
    print("✓ Logged in")

    # Manually do the create-book flow
    create_url = f"{session.base_url}/create-book/"

    # Step 1: GET create-book page
    async with session._session.get(create_url) as resp:
        html = await resp.text()
        # Extract CSRF
        import re

        csrf = re.search(
            r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)["\']', html
        )
        csrf_token = csrf.group(1) if csrf else None
        print(f"✓ Got CSRF token: {csrf_token[:20]}...")

    # Step 2: POST initial data
    data1 = {
        "csrfmiddlewaretoken": csrf_token,
        "title": "Test Book Response Debug",
        "add_author": "Test Author",
    }
    async with session._session.post(
        create_url, data=data1, allow_redirects=False
    ) as resp:
        html = await resp.text()
        print(f"✓ First POST: status={resp.status}, html_length={len(html)}")
        # Extract CSRF from confirm page
        csrf = re.search(
            r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)["\']', html
        )
        csrf_confirm = csrf.group(1) if csrf else None

    # Step 3: POST confirmation
    data2 = {
        "csrfmiddlewaretoken": csrf_confirm,
        "title": "Test Book Response Debug",
        "add_author": "Test Author",
        "parent_work": "0",
    }
    async with session._session.post(
        create_url, data=data2, allow_redirects=False
    ) as resp:
        html = await resp.text()
        print("\n=== CONFIRM POST RESPONSE ===")
        print(f"Status: {resp.status}")
        print(f"Headers: {dict(resp.headers)}")
        print(f"HTML length: {len(html)} bytes")
        print("\n=== HTML CONTENT (first 2000 chars) ===")
        print(html[:2000])
        print("\n=== SEARCHING FOR BOOK ID ===")
        # Look for book ID patterns
        book_id_match = re.search(r"/book/(\d+)", html)
        if book_id_match:
            print(f"✓ Found book ID in HTML: {book_id_match.group(1)}")
        else:
            print("✗ No book ID found in HTML")

        # Check if it's an error page
        if "error" in html.lower() or "invalid" in html.lower():
            print("⚠ HTML contains error keywords")

        # Save full HTML for inspection
        with open("/tmp/bookwyrm_confirm_response.html", "w") as f:
            f.write(html)
        print("\n✓ Full HTML saved to /tmp/bookwyrm_confirm_response.html")

    await session.close()


if __name__ == "__main__":
    asyncio.run(test())

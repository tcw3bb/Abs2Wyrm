#!/usr/bin/env python3
"""
Local BookWyrm integration test script.

This script tests the book creation flow against a local BookWyrm instance.
Run with: python tests/local_bookwyrm_test.py

Prerequisites:
- Local BookWyrm running at http://127.0.0.1:8081
- Admin user created (absadmin / TestPass123)
"""

import asyncio
import re
import sys

import aiohttp

BASE_URL = "http://127.0.0.1:8081"
USERNAME = "absadmin"
PASSWORD = "TestPass123"


def extract_csrf(html: str) -> str | None:
    """Extract CSRF token from HTML."""
    match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
    return match.group(1) if match else None


async def test_create_book() -> None:
    """Test the full book creation flow."""
    async with aiohttp.ClientSession(
        cookie_jar=aiohttp.CookieJar(),
        connector=aiohttp.TCPConnector(ssl=False),
    ) as session:
        print("Step 1: Getting login page...")
        async with session.get(f"{BASE_URL}/login/") as resp:
            login_html = await resp.text()
            csrf_login = extract_csrf(login_html)
            if not csrf_login:
                print("ERROR: Could not get CSRF from login page")
                return
            print(f"  Got CSRF: {csrf_login[:20]}...")

        print("\nStep 2: Logging in...")
        async with session.post(
            f"{BASE_URL}/login/",
            data={
                "csrfmiddlewaretoken": csrf_login,
                "localname": USERNAME,
                "password": PASSWORD,
            },
            allow_redirects=True,
        ) as resp:
            home_html = await resp.text()
            if USERNAME in home_html:
                print(f"  Logged in as {USERNAME}")
            else:
                print("  ERROR: Login failed")
                return

        print("\nStep 3: Getting create-book page...")
        async with session.get(f"{BASE_URL}/create-book/") as resp:
            create_html = await resp.text()
            csrf_create = extract_csrf(create_html)
            if not csrf_create:
                print("  ERROR: Could not get CSRF from create-book page")
                return
            print(f"  Got CSRF: {csrf_create[:20]}...")

        print("\nStep 4: Submitting book creation (step 1)...")
        async with session.post(
            f"{BASE_URL}/create-book/",
            data={
                "csrfmiddlewaretoken": csrf_create,
                "title": "Abs2Wyrm Test Book",
                "add_author": "Abs2Wyrm Author",
            },
            allow_redirects=False,
        ) as resp:
            step1_html = await resp.text()
            if "confirm_mode" in step1_html:
                print("  Got confirm page (expected)")
            else:
                print("  WARNING: Did not get confirm page")
                if "Forbidden" in step1_html or "CSRF" in step1_html:
                    print("  ERROR: CSRF error detected")
                    return

            csrf_confirm = extract_csrf(step1_html)
            if not csrf_confirm:
                print("  ERROR: Could not get CSRF from confirm page")
                return
            print(f"  Got confirm CSRF: {csrf_confirm[:20]}...")

        print("\nStep 5: Confirming book creation (step 2)...")
        async with session.post(
            f"{BASE_URL}/create-book/",
            data={
                "csrfmiddlewaretoken": csrf_confirm,
                "title": "Abs2Wyrm Test Book",
                "add_author": "Abs2Wyrm Author",
                "parent_work": "0",
                "cover-url": "",
            },
            allow_redirects=False,
        ) as resp:
            location = resp.headers.get("Location", "")
            print(f"  Redirect location: {location}")

            if "/book/" in location:
                book_id = re.search(r"/book/(\d+)", location)
                if book_id:
                    print(f"\n✓ SUCCESS: Book created with ID {book_id.group(1)}")
                    return

            # Try to get the response body if no redirect
            final_html = await resp.text()
            if "/book/" in final_html:
                book_id = re.search(r"/book/(\d+)", final_html)
                if book_id:
                    print(f"\n✓ SUCCESS: Book created with ID {book_id.group(1)}")
                    return

            print("\n✗ FAILED: Could not determine if book was created")
            print(f"  Status: {resp.status}")

        print("\nStep 6: Verifying book exists...")
        async with session.get(
            f"{BASE_URL}/search?q=Abs2Wyrm+Test+Book&type=book"
        ) as resp:
            search_html = await resp.text()
            if "Abs2Wyrm Test Book" in search_html:
                print("  ✓ Book found in search results")
            else:
                print("  ✗ Book not found in search results")


def main() -> int:
    """Run the test."""
    print("=" * 60)
    print("Local BookWyrm Book Creation Test")
    print("=" * 60)
    print(f"Target: {BASE_URL}")
    print(f"User: {USERNAME}")
    print()

    asyncio.run(test_create_book())
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Debug script to investigate BookWyrm login issues.

Tests the login flow step-by-step with detailed logging.
"""

import asyncio

import aiohttp


async def test_bookwyrm_login_debug():
    """Debug BookWyrm login process."""

    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    base_url = f"https://{domain}"

    print(f"Testing BookWyrm login to: {base_url}")
    print(f"Username: {username}\n")

    # Create session with realistic headers
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
        "DNT": "1",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        try:
            # Step 1: Get login page
            print("Step 1: Fetching login page...")
            async with session.get(f"{base_url}/login") as response:
                print(f"  Status: {response.status}")
                print(f"  Headers: {dict(response.headers)}")

                if response.status != 200:
                    print(f"\n❌ Failed to access login page: {response.status}")
                    text = await response.text()
                    print(f"Response: {text[:500]}")
                    return False

                html = await response.text()
                print(f"  Page length: {len(html)} bytes")

                # Check for CSRF token in cookies
                csrf_token = None
                if "csrftoken" in session.cookie_jar._cookies.get(domain, {}):
                    csrf_token = session.cookie_jar._cookies[domain]["csrftoken"].value
                    print(f"  CSRF token from cookies: {csrf_token[:20]}...")
                else:
                    print("  ⚠ No CSRF token in cookies, checking HTML...")
                    # Try to extract from HTML
                    import re

                    match = re.search(
                        r'name=["\']csrfmiddlewaretoken["\'] value=["\']([^"\']+)["\']',
                        html,
                    )
                    if match:
                        csrf_token = match.group(1)
                        print(f"  CSRF token from HTML: {csrf_token[:20]}...")
                    else:
                        print("  ❌ Could not find CSRF token in HTML")
                        return False

            print("\n✓ Successfully retrieved login page and CSRF token\n")

            # Step 2: Check if we can access the site
            print("Step 2: Testing if site is accessible...")
            async with session.get(base_url) as response:
                print(f"  Homepage status: {response.status}")
                if response.status == 200:
                    print("  ✓ Site is accessible\n")

            # Step 3: Attempt login
            print("Step 3: Attempting login...")
            login_data = {
                "username": username,
                "password": password,
                "csrfmiddlewaretoken": csrf_token,
            }

            # Add Referer header for login POST
            login_headers = {
                "Referer": f"{base_url}/login",
                "Origin": base_url,
            }

            async with session.post(
                f"{base_url}/login",
                data=login_data,
                headers=login_headers,
                allow_redirects=False,  # Don't follow redirects to see actual response
            ) as response:
                print(f"  Login POST status: {response.status}")
                print(f"  Response headers: {dict(response.headers)}")

                # Check cookies
                print("\n  Cookies after login:")
                for cookie in session.cookie_jar:
                    print(f"    {cookie.key}: {cookie.value[:30]}...")

                if response.status == 403:
                    print("\n❌ Got 403 Forbidden")
                    text = await response.text()
                    print(f"Response body: {text[:1000]}")
                    return False
                if response.status in (200, 302):
                    print("\n✅ Login appears successful!")
                    return True
                print(f"\n⚠ Unexpected status: {response.status}")
                return False

        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback

            traceback.print_exc()
            return False


if __name__ == "__main__":
    print("=" * 60)
    print("BookWyrm Login Debug Test")
    print("=" * 60)
    print()

    success = asyncio.run(test_bookwyrm_login_debug())
    import sys

    sys.exit(0 if success else 1)

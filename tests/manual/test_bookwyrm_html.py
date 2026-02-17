#!/usr/bin/env python3
"""Fetch and display BookWyrm login page HTML to inspect CSRF token."""

import asyncio

import aiohttp


async def fetch_login_page():
    """Fetch BookWyrm login page."""

    url = "https://bookwyrm.social/login"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.get(url) as response:
            html = await response.text()

            print("=" * 60)
            print("BookWyrm Login Page HTML")
            print("=" * 60)
            print()
            print(html)
            print()
            print("=" * 60)

            # Search for csrf-related content
            print("\nSearching for CSRF token patterns:")
            import re

            patterns = [
                (r"csrfmiddlewaretoken", "csrfmiddlewaretoken keyword"),
                (r"csrf[_-]?token", "csrf_token/csrf-token"),
                (r'name=["\']([^"\']*csrf[^"\']*)["\']', "name attribute with csrf"),
                (r"<input[^>]*hidden[^>]*>", "hidden input fields"),
            ]

            for pattern, desc in patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                if matches:
                    print(f"\n  ✓ Found {desc}:")
                    for match in matches[:5]:  # Show first 5 matches
                        print(f"    {match}")

            # Check cookies
            print("\nCookies received:")
            for cookie in session.cookie_jar:
                print(f"  {cookie.key} = {cookie.value}")


if __name__ == "__main__":
    asyncio.run(fetch_login_page())

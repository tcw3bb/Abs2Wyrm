#!/usr/bin/env python3
"""Test if bookrastinating.com allows login without Anubis."""

import asyncio

import aiohttp


async def test_bookrastinating():
    """Test bookrastinating.com login page."""

    url = "https://bookrastinating.com/login"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }

    async with aiohttp.ClientSession(headers=headers) as session:
        async with session.get(url) as response:
            print(f"Status: {response.status}")
            html = await response.text()
            print(f"Page length: {len(html)} bytes")

            # Check for Anubis
            if "anubis" in html.lower():
                print("❌ Has Anubis protection")
                return False

            # Check for login form
            if "csrfmiddlewaretoken" in html:
                print("✅ Has login form (no Anubis!)")
                print("\nThis instance can be used for the sync service!")
                return True

            # Show first 500 chars to see what we got
            print("\nFirst 500 characters:")
            print(html[:500])
            return False


if __name__ == "__main__":
    asyncio.run(test_bookrastinating())

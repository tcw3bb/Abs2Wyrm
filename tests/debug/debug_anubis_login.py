#!/usr/bin/env python3
"""
Debug script to see what the login page looks like after Anubis bypass.
"""

import asyncio
import sys

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")

from src.bookwyrm.session import BookWyrmSession


async def debug_login():
    session = BookWyrmSession(
        base_url="http://127.0.0.1:8081",
        username="absadmin",
        password="TestPass123",
    )

    try:
        # Attempt login (will trigger Anubis bypass)
        await session.login()
        print("✓ Login successful!")

    except Exception as e:
        print(f"✗ Login failed: {e}")

        # Check what we got
        if session._session:
            print("\n=== Cookies in jar ===")
            for cookie in session._session.cookie_jar:
                print(
                    f"  {cookie.key}={cookie.value[:50] if len(cookie.value) > 50 else cookie.value}"
                )
                print(f"    domain={cookie['domain']}, path={cookie['path']}")

            # Try to fetch login page manually
            print("\n=== Fetching login page ===")
            async with session._session.get(f"{session.base_url}/login") as resp:
                html = await resp.text()
                print(f"Status: {resp.status}")
                print(f"HTML length: {len(html)} bytes")
                print(f"HTML preview:\n{html[:500]}")

                # Look for CSRF token
                if "csrfmiddlewaretoken" in html:
                    print("\n✓ CSRF token found in HTML")
                else:
                    print("\n✗ No CSRF token in HTML")

    finally:
        await session.close()


if __name__ == "__main__":
    asyncio.run(debug_login())

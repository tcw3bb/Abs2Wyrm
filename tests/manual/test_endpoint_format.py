#!/usr/bin/env python3
"""
Test which reading-status endpoint format BookWyrm uses.
"""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.session import BookWyrmSession


async def test_endpoint_formats():
    """Test both endpoint formats to see which one works."""

    print("Testing BookWyrm Reading-Status Endpoint Formats")
    print("=" * 70)

    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    book_id = 8069  # Dune (Edition)

    async with BookWyrmSession(
        domain=domain, username=username, password=password
    ) as session:
        await session.login()
        print("✓ Authenticated to BookWyrm\n")

        csrf_token = session.get_csrf_token()
        print(f"CSRF Token: {csrf_token[:20]}...\n")

        # Format 1: Book ID in form data (current implementation)
        print("Format 1: POST /reading-status/start (book_id in form data)")
        print(f"URL: https://{domain}/reading-status/start")
        print(f"Data: {{'book': {book_id}, 'csrfmiddlewaretoken': '...'}}")

        try:
            async with session._session.post(
                f"https://{domain}/reading-status/start",
                data={
                    "book": str(book_id),
                    "csrfmiddlewaretoken": csrf_token,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as response:
                print(f"Response: {response.status} {response.reason}")
                if response.status == 200:
                    print("✅ Format 1 WORKS!\n")
                elif response.status == 404:
                    print("❌ Format 1 returns 404\n")
                else:
                    text = await response.text()
                    print(f"Response body: {text[:200]}...\n")
        except Exception as e:
            print(f"❌ Format 1 failed: {e}\n")

        # Format 2: Book ID in URL path (old research)
        print("Format 2: POST /reading-status/start/{book_id} (book_id in URL)")
        print(f"URL: https://{domain}/reading-status/start/{book_id}")
        print("Data: {'csrfmiddlewaretoken': '...'}")

        try:
            async with session._session.post(
                f"https://{domain}/reading-status/start/{book_id}",
                data={
                    "csrfmiddlewaretoken": csrf_token,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as response:
                print(f"Response: {response.status} {response.reason}")
                if response.status == 200:
                    print("✅ Format 2 WORKS!\n")
                elif response.status == 404:
                    print("❌ Format 2 returns 404\n")
                else:
                    text = await response.text()
                    print(f"Response body: {text[:200]}...\n")
        except Exception as e:
            print(f"❌ Format 2 failed: {e}\n")

        # Format 3: Try without CSRF to see if that's the issue
        print("Format 3: POST /reading-status/start/{book_id} (NO CSRF)")
        print(f"URL: https://{domain}/reading-status/start/{book_id}")
        print("Data: {}")

        try:
            async with session._session.post(
                f"https://{domain}/reading-status/start/{book_id}",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as response:
                print(f"Response: {response.status} {response.reason}")
                if response.status == 200:
                    print("✅ Format 3 WORKS!\n")
                elif response.status in [403, 405]:
                    print(
                        f"❌ Format 3 returns {response.status} (expected - CSRF required)\n"
                    )
                elif response.status == 404:
                    print("❌ Format 3 returns 404\n")
                else:
                    text = await response.text()
                    print(f"Response body: {text[:200]}...\n")
        except Exception as e:
            print(f"❌ Format 3 failed: {e}\n")


if __name__ == "__main__":
    asyncio.run(test_endpoint_formats())

#!/usr/bin/env python3
"""
Test if /reading-status/start accepts progress parameter for updates.
"""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.session import BookWyrmSession


async def test_start_with_progress():
    """Test calling start endpoint with progress parameter."""

    print("Testing /reading-status/start with progress parameter")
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

        # Test 1: Start with no progress (baseline)
        print("Test 1: POST /reading-status/start/{book_id} (no progress)")
        url = f"https://{domain}/reading-status/start/{book_id}"
        data = {"csrfmiddlewaretoken": csrf_token}
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"https://{domain}",
        }

        async with session._session.post(url, data=data, headers=headers) as response:
            print(f"Response: {response.status} {response.reason}")
            if response.status == 200:
                print("✅ Start without progress works\n")
            else:
                print(f"❌ Failed: {response.status}\n")

        # Test 2: Start with progress parameter
        print("Test 2: POST /reading-status/start/{book_id} (with progress=25)")
        data = {
            "csrfmiddlewaretoken": csrf_token,
            "progress": "25",
            "progress_mode": "PCT",
        }

        async with session._session.post(url, data=data, headers=headers) as response:
            print(f"Response: {response.status} {response.reason}")
            if response.status == 200:
                print("✅ Start with progress works!\n")
            else:
                print(f"❌ Failed: {response.status}\n")

        # Test 3: Try with different progress value
        print("Test 3: POST /reading-status/start/{book_id} (with progress=50)")
        data = {
            "csrfmiddlewaretoken": csrf_token,
            "progress": "50",
            "progress_mode": "PCT",
        }

        async with session._session.post(url, data=data, headers=headers) as response:
            print(f"Response: {response.status} {response.reason}")
            if response.status == 200:
                print("✅ Start with progress=50 works!\n")
            else:
                print(f"❌ Failed: {response.status}\n")


if __name__ == "__main__":
    asyncio.run(test_start_with_progress())

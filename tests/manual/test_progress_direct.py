#!/usr/bin/env python3
"""
Direct test of BookWyrm progress update API.
"""

import asyncio
import aiohttp


async def test_progress_api():
    base_url = "https://bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    book_id = 1894739  # Task Force Hammer

    async with aiohttp.ClientSession() as session:
        print("[1] Logging in...")
        
        # Get CSRF token
        async with session.get(f"{base_url}/login") as resp:
            from yarl import URL
            cookies = session.cookie_jar.filter_cookies(URL(base_url))
            csrf_token = cookies.get('csrftoken')
            print(f"   CSRF token: {csrf_token.value[:20]}...")

        # Login
        login_data = aiohttp.FormData()
        login_data.add_field('localname', username)
        login_data.add_field('password', password)
        login_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        async with session.post(f"{base_url}/login", data=login_data, 
                               headers={'Referer': f"{base_url}/login"},
                               allow_redirects=False) as resp:
            print(f"   Login response: {resp.status}")
            print(f"   Redirect: {resp.headers.get('Location', 'None')}")

        # Check if logged in
        async with session.get(f"{base_url}/user/{username}") as resp:
            print(f"   User page status: {resp.status}")

        # Update progress
        print("\n[2] Updating progress to 25%...")
        
        # Get fresh CSRF token
        async with session.get(f"{base_url}/book/{book_id}") as resp:
            cookies = session.cookie_jar.filter_cookies(URL(base_url))
            csrf_token = cookies.get('csrftoken')
            print(f"   Fresh CSRF token: {csrf_token.value[:20]}...")

        progress_data = aiohttp.FormData()
        progress_data.add_field('progress', '25')
        progress_data.add_field('progress_mode', 'PCT')
        progress_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        async with session.post(
            f"{base_url}/reading-status/start/{book_id}",
            data=progress_data,
            headers={'Referer': f"{base_url}/book/{book_id}"},
            allow_redirects=False
        ) as resp:
            print(f"   Progress update response: {resp.status}")
            print(f"   Location: {resp.headers.get('Location', 'None')}")
            print(f"   Body: {await resp.text()[:200]}")

        # Check the book page again to see if progress updated
        print("\n[3] Checking book page for progress...")
        async with session.get(f"{base_url}/book/{book_id}") as resp:
            text = await resp.text()
            if '25%' in text or 'progress' in text.lower():
                print("   ✓ Progress information found!")
            else:
                print("   ✗ No progress found on book page")
                # Print relevant section
                if '<div class="progress' in text:
                    start = text.find('<div class="progress')
                    print(text[start:start+500])

        await session.close()


if __name__ == "__main__":
    asyncio.run(test_progress_api())
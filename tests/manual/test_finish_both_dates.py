#!/usr/bin/env python3
"""
Test marking book as finished with BOTH start_date and finish_date.

This tests the scenario where a book is already finished when first detected,
so it needs both dates passed to /reading-status/finish endpoint.
"""

import asyncio
import aiohttp
from datetime import datetime, timedelta


async def test_finish_with_both_dates():
    """Test BookWyrm finish endpoint with both start and finish dates."""
    
    # BookWyrm credentials
    base_url = "https://bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    
    # Test book: After the Map (known to exist)
    test_isbn = "9780226339535"
    
    # Dates to test - simulating a book finished a while ago
    start_date = "2025-12-10"  # Started in December
    finish_date = "2025-12-15"  # Finished 5 days later
    
    async with aiohttp.ClientSession() as session:
        print("=" * 60)
        print("TESTING FINISH WITH BOTH START + FINISH DATES")
        print(f"Start date: {start_date}")
        print(f"Finish date: {finish_date}")
        print("=" * 60)
        
        # Step 1: Login
        print(f"\n[1] Logging in...")
        async with session.get(f"{base_url}/login") as response:
            await asyncio.sleep(5)
            from yarl import URL
            cookies = session.cookie_jar.filter_cookies(URL(base_url))
            csrf_token = cookies.get('csrftoken')
            
            if not csrf_token:
                print("❌ No CSRF token")
                return
        
        login_data = aiohttp.FormData()
        login_data.add_field('localname', username)
        login_data.add_field('password', password)
        login_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        async with session.post(f"{base_url}/login", data=login_data, headers={'Referer': f"{base_url}/login"}, allow_redirects=True) as response:
            if response.status == 200 and "/login" not in str(response.url):
                print(f"✅ Login successful")
            else:
                print(f"❌ Login failed")
                return
        
        # Step 2: Search for book
        print(f"\n[2] Searching for book...")
        async with session.get(f"{base_url}/isbn/{test_isbn}.json") as response:
            if response.status == 200:
                data = await response.json()
                if isinstance(data, list) and data:
                    book = data[0]
                    book_id = int(book.get('key', '').rstrip("/").split("/")[-1])
                    print(f"✅ Found book ID: {book_id}")
                else:
                    print("❌ Book not found")
                    return
            else:
                print(f"❌ Search failed")
                return
        
        # Step 3: Mark as finished WITH BOTH start_date and finish_date
        print(f"\n[3] Marking as finished with BOTH dates")
        print(f"    start_date={start_date}")
        print(f"    finish_date={finish_date}")
        await asyncio.sleep(1)
        
        from yarl import URL
        cookies = session.cookie_jar.filter_cookies(URL(base_url))
        csrf_token = cookies.get('csrftoken')
        
        finish_data = aiohttp.FormData()
        finish_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        finish_data.add_field('start_date', start_date)  # ← NEW: Also pass start_date
        finish_data.add_field('finish_date', finish_date)
        
        async with session.post(
            f"{base_url}/reading-status/finish/{book_id}",
            data=finish_data,
            headers={'Referer': f"{base_url}/book/{book_id}"},
            allow_redirects=False
        ) as response:
            print(f"  Response status: {response.status}")
            if response.status in (200, 302):
                print(f"  ✅ Book marked as finished with BOTH dates")
            else:
                print(f"  ⚠️  Status {response.status}")
                body = await response.text()
                print(f"  Response: {body[:500]}")
        
        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        print(f"\nCheck BookWyrm:")
        print(f"https://bookwyrm.social/user/{username}")
        print(f"\nExpected:")
        print(f"  Started: {start_date}")
        print(f"  Finished: {finish_date}")
        print(f"\nThis simulates a book that was already finished when")
        print(f"first detected by sync service (never went through 'reading' state)")


if __name__ == "__main__":
    asyncio.run(test_finish_with_both_dates())

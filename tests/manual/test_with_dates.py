#!/usr/bin/env python3
"""
Test progress update with start/finish dates for ISBN 9780226339535 (After the Map).

This script tests sending start_date and finish_date to BookWyrm.
"""

import asyncio
import aiohttp
from datetime import datetime, timedelta


async def test_with_dates():
    """Test BookWyrm progress update with dates."""
    
    # BookWyrm credentials
    base_url = "https://bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    
    # Test book: After the Map
    test_isbn = "9780226339535"
    
    # Dates to test
    start_date = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")  # 7 days ago
    finish_date = datetime.now().strftime("%Y-%m-%d")  # Today
    
    async with aiohttp.ClientSession() as session:
        print("=" * 60)
        print("TESTING WITH START/FINISH DATES")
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
        
        # Step 3: Add to shelf WITH start_date
        print(f"\n[3] Adding to shelf with start_date={start_date}")
        from yarl import URL
        cookies = session.cookie_jar.filter_cookies(URL(base_url))
        csrf_token = cookies.get('csrftoken')
        
        add_data = aiohttp.FormData()
        add_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        add_data.add_field('start_date', start_date)
        
        async with session.post(
            f"{base_url}/reading-status/start/{book_id}",
            data=add_data,
            headers={'Referer': f"{base_url}/book/{book_id}"},
            allow_redirects=False
        ) as response:
            print(f"  Response status: {response.status}")
            if response.status in (200, 302):
                print(f"  ✅ Book added with start date")
            else:
                print(f"  ⚠️  Status {response.status}")
        
        # Step 4: Update progress to 50%
        print(f"\n[4] Updating progress to 50%")
        await asyncio.sleep(1)
        
        from yarl import URL
        cookies = session.cookie_jar.filter_cookies(URL(base_url))
        csrf_token = cookies.get('csrftoken')
        
        progress_data = aiohttp.FormData()
        progress_data.add_field('progress', '50')
        progress_data.add_field('progress_mode', 'PCT')
        progress_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        async with session.post(
            f"{base_url}/reading-status/start/{book_id}",
            data=progress_data,
            headers={'Referer': f"{base_url}/book/{book_id}"},
            allow_redirects=False
        ) as response:
            print(f"  Response status: {response.status}")
            if response.status in (200, 302):
                print(f"  ✅ Progress updated to 50%")
        
        # Step 5: Mark as finished WITH finish_date
        print(f"\n[5] Marking as finished with finish_date={finish_date}")
        await asyncio.sleep(1)
        
        from yarl import URL
        cookies = session.cookie_jar.filter_cookies(URL(base_url))
        csrf_token = cookies.get('csrftoken')
        
        finish_data = aiohttp.FormData()
        finish_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        finish_data.add_field('finish_date', finish_date)
        
        async with session.post(
            f"{base_url}/reading-status/finish/{book_id}",
            data=finish_data,
            headers={'Referer': f"{base_url}/book/{book_id}"},
            allow_redirects=False
        ) as response:
            print(f"  Response status: {response.status}")
            if response.status in (200, 302):
                print(f"  ✅ Book marked as finished with finish date")
            else:
                print(f"  ⚠️  Status {response.status}")
        
        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        print(f"\nCheck BookWyrm:")
        print(f"https://bookwyrm.social/user/{username}")
        print(f"\nExpected:")
        print(f"  Started: {start_date}")
        print(f"  Finished: {finish_date}")


if __name__ == "__main__":
    asyncio.run(test_with_dates())

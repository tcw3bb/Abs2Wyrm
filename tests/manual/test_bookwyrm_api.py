#!/usr/bin/env python3
"""
Test BookWyrm API progress updates directly without browser.

Tests the actual API endpoints used by the sync service.
"""

import asyncio
import aiohttp
import sys


async def test_bookwyrm_api():
    """Test BookWyrm API for progress updates."""
    
    # BookWyrm credentials
    base_url = "https://bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"
    
    # Use a popular book that definitely exists - The Hobbit
    test_isbn = "9780547928227"
    
    async with aiohttp.ClientSession() as session:
        print("=" * 60)
        print("TESTING BOOKWYRM PROGRESS UPDATE API")
        print("=" * 60)
        
        # Step 1: Get login page for CSRF token
        print(f"\n[1] Getting CSRF token from {base_url}/login")
        async with session.get(f"{base_url}/login") as response:
            await asyncio.sleep(5)  # Wait for Anubis challenge
            cookies = session.cookie_jar.filter_cookies(base_url)
            csrf_token = cookies.get('csrftoken')
            
            if csrf_token:
                print(f"✅ Got CSRF token: {csrf_token.value[:20]}...")
            else:
                print("❌ No CSRF token found")
                return
        
        # Step 2: Login
        print(f"\n[2] Logging in as {username}")
        login_data = aiohttp.FormData()
        login_data.add_field('localname', username)
        login_data.add_field('password', password)
        login_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        headers = {
            'Referer': f"{base_url}/login"
        }
        
        async with session.post(f"{base_url}/login", data=login_data, headers=headers, allow_redirects=True) as response:
            print(f"Login response status: {response.status}")
            
            if response.status == 200:
                # Check if we're redirected away from /login
                final_url = str(response.url)
                if "/login" not in final_url:
                    print(f"✅ Login successful - Redirected to: {final_url}")
                else:
                    print("❌ Login failed - still on login page")
                    return
            else:
                print(f"❌ Login failed with status {response.status}")
                return
        
        # Step 3: Search for book by ISBN
        print(f"\n[3] Searching for book by ISBN: {test_isbn}")
        async with session.get(f"{base_url}/isbn/{test_isbn}.json") as response:
            if response.status == 200:
                data = await response.json()
                
                # ISBN endpoint returns array with single result
                if isinstance(data, list) and data:
                    book = data[0]
                    # Extract book ID from key URL (e.g., "https://bookwyrm.social/book/12345")
                    key = book.get('key', '')
                    book_id = None
                    if key:
                        parts = key.rstrip("/").split("/")
                        if parts:
                            try:
                                book_id = int(parts[-1])
                            except ValueError:
                                print(f"❌ Could not extract book ID from key: {key}")
                                return
                    
                    if not book_id:
                        print(f"❌ Could not find book ID in response")
                        return
                    
                    book_title = book.get('title', 'Unknown')
                    print(f"✅ Found book: {book_title}")
                    print(f"✅ Book ID: {book_id}")
                    print(f"✅ Book URL: {key}")
                elif isinstance(data, dict):
                    # Fallback for dict format
                    key = data.get('key', '')
                    book_id = None
                    if key:
                        parts = key.rstrip("/").split("/")
                        if parts:
                            try:
                                book_id = int(parts[-1])
                            except ValueError:
                                print(f"❌ Could not extract book ID from key: {key}")
                                return
                    
                    if not book_id:
                        print(f"❌ Could not find book ID in response")
                        return
                    
                    book_title = data.get('title', 'Unknown')
                    print(f"✅ Found book: {book_title}")
                    print(f"✅ Book ID: {book_id}")
                else:
                    print(f"❌ Unexpected response format: {type(data)}")
                    return
            elif response.status == 404:
                print(f"❌ Book not found for ISBN {test_isbn}")
                return
            else:
                print(f"❌ Search failed with status {response.status}")
                return
        
        # Step 4: Add book to "Currently Reading" shelf
        print(f"\n[4] Adding book {book_id} to 'Currently Reading' shelf")
        
        # Get fresh CSRF token
        cookies = session.cookie_jar.filter_cookies(base_url)
        csrf_token = cookies.get('csrftoken')
        
        add_data = aiohttp.FormData()
        add_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        headers = {
            'Referer': f"{base_url}/book/{book_id}",
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        async with session.post(
            f"{base_url}/reading-status/start/{book_id}",
            data=add_data,
            headers=headers,
            allow_redirects=False
        ) as response:
            print(f"Add to shelf response status: {response.status}")
            
            if response.status in (200, 302):
                print(f"✅ Book added to 'Currently Reading' shelf")
            else:
                print(f"⚠️  Unexpected status {response.status} (may still work)")
                response_text = await response.text()
                print(f"Response preview: {response_text[:200]}")
        
        # Step 5: Update progress to different percentages
        test_percentages = [25, 50, 75]
        
        for percentage in test_percentages:
            print(f"\n[5.{test_percentages.index(percentage) + 1}] Updating progress to {percentage}%")
            
            # Get fresh CSRF token
            cookies = session.cookie_jar.filter_cookies(base_url)
            csrf_token = cookies.get('csrftoken')
            
            progress_data = aiohttp.FormData()
            progress_data.add_field('progress', str(percentage))
            progress_data.add_field('progress_mode', 'PCT')
            progress_data.add_field('csrfmiddlewaretoken', csrf_token.value)
            
            headers = {
                'Referer': f"{base_url}/book/{book_id}",
                'Content-Type': 'application/x-www-form-urlencoded'
            }
            
            async with session.post(
                f"{base_url}/reading-status/start/{book_id}",
                data=progress_data,
                headers=headers,
                allow_redirects=False
            ) as response:
                print(f"  Progress update response status: {response.status}")
                
                if response.status in (200, 302):
                    print(f"  ✅ Progress updated to {percentage}%")
                else:
                    print(f"  ❌ Progress update failed with status {response.status}")
                    response_text = await response.text()
                    print(f"  Response preview: {response_text[:200]}")
            
            await asyncio.sleep(1)
        
        # Step 6: Mark as finished
        print(f"\n[6] Marking book as finished")
        
        cookies = session.cookie_jar.filter_cookies(base_url)
        csrf_token = cookies.get('csrftoken')
        
        finish_data = aiohttp.FormData()
        finish_data.add_field('csrfmiddlewaretoken', csrf_token.value)
        
        headers = {
            'Referer': f"{base_url}/book/{book_id}",
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        async with session.post(
            f"{base_url}/reading-status/finish/{book_id}",
            data=finish_data,
            headers=headers,
            allow_redirects=False
        ) as response:
            print(f"Mark finished response status: {response.status}")
            
            if response.status in (200, 302):
                print(f"✅ Book marked as finished and moved to 'Read' shelf")
            else:
                print(f"❌ Mark finished failed with status {response.status}")
                response_text = await response.text()
                print(f"Response preview: {response_text[:200]}")
        
        print("\n" + "=" * 60)
        print("TEST COMPLETE")
        print("=" * 60)
        print(f"\nVerify in BookWyrm UI:")
        print(f"1. Visit: {base_url}/user/{username}")
        print(f"2. Check 'Read' shelf for: {book_title}")
        print(f"3. Book should show as 100% complete")


if __name__ == "__main__":
    asyncio.run(test_bookwyrm_api())

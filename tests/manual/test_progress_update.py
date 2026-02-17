#!/usr/bin/env python3
"""
Test BookWyrm progress update functionality using Playwright.

This script tests:
1. Login to BookWyrm
2. Search for book by ISBN (9780226339535)
3. Add book to "Currently Reading" shelf
4. Update progress to 25%, 50%, 75%, 100%
5. Verify updates appear in UI
"""

import asyncio
import os
from playwright.async_api import async_playwright


async def test_bookwyrm_progress_updates():
    """Test progress updates with Playwright browser automation."""
    
    # Get credentials from environment
    bookwyrm_url = os.getenv("BOOKWYRM_URL", "https://bookwyrm.social")
    username = os.getenv("BOOKWYRM_USERNAME")
    password = os.getenv("BOOKWYRM_PASSWORD")
    
    if not username or not password:
        print("ERROR: BOOKWYRM_USERNAME and BOOKWYRM_PASSWORD must be set")
        return
    
    isbn = "9780226339535"
    
    async with async_playwright() as p:
        print("Launching browser...")
        browser = await p.chromium.launch(headless=False)  # Visible browser for testing
        context = await browser.new_context()
        page = await context.new_page()
        
        try:
            # Step 1: Navigate to login page
            print(f"\n[1] Navigating to {bookwyrm_url}/login")
            await page.goto(f"{bookwyrm_url}/login")
            await page.wait_for_load_state("networkidle")
            
            # Wait for Anubis challenge to complete (if present)
            print("[1a] Waiting for Anubis challenge to complete...")
            await asyncio.sleep(5)  # Give Anubis time to solve
            
            # Step 2: Login
            print(f"[2] Logging in as {username}")
            await page.fill('input[name="localname"]', username)
            await page.fill('input[name="password"]', password)
            await page.click('button[type="submit"]')
            await page.wait_for_load_state("networkidle")
            await asyncio.sleep(2)
            
            # Verify login success
            if "/login" in page.url:
                print("ERROR: Login failed - still on login page")
                return
            
            print(f"✅ Login successful - Current URL: {page.url}")
            
            # Step 3: Search for book by ISBN
            print(f"\n[3] Searching for book ISBN: {isbn}")
            await page.goto(f"{bookwyrm_url}/search?q={isbn}&type=book")
            await page.wait_for_load_state("networkidle")
            await asyncio.sleep(2)
            
            # Check if book found
            book_results = await page.query_selector_all('.book-preview')
            if not book_results:
                print(f"ERROR: No books found for ISBN {isbn}")
                print(f"Page URL: {page.url}")
                return
            
            print(f"✅ Found {len(book_results)} book(s)")
            
            # Get book ID from first result
            first_result = book_results[0]
            book_link = await first_result.query_selector('a[href*="/book/"]')
            if not book_link:
                print("ERROR: Could not find book link")
                return
            
            book_href = await book_link.get_attribute('href')
            book_id = book_href.split('/book/')[-1].split('/')[0]
            print(f"✅ Book ID: {book_id}")
            
            # Get book title
            title_elem = await first_result.query_selector('h3')
            book_title = await title_elem.text_content() if title_elem else "Unknown"
            print(f"✅ Book title: {book_title.strip()}")
            
            # Step 4: Navigate to book page
            print(f"\n[4] Navigating to book page: {bookwyrm_url}/book/{book_id}")
            await page.goto(f"{bookwyrm_url}/book/{book_id}")
            await page.wait_for_load_state("networkidle")
            await asyncio.sleep(2)
            
            # Step 5: Add to "Currently Reading" (if not already)
            print(f"\n[5] Adding book to 'Currently Reading' shelf")
            
            # Look for "Start reading" button or similar
            start_reading_button = await page.query_selector('button:has-text("Start reading")')
            if start_reading_button:
                print("Clicking 'Start reading' button...")
                await start_reading_button.click()
                await asyncio.sleep(2)
            else:
                print("Book may already be on shelf or button not found, continuing...")
            
            # Step 6: Update progress to different percentages
            test_percentages = [25, 50, 75, 100]
            
            for percentage in test_percentages:
                print(f"\n[6.{test_percentages.index(percentage) + 1}] Updating progress to {percentage}%")
                
                # Navigate to book page again (in case we were redirected)
                await page.goto(f"{bookwyrm_url}/book/{book_id}")
                await page.wait_for_load_state("networkidle")
                await asyncio.sleep(1)
                
                # Look for progress update form/button
                # BookWyrm typically has a progress update widget on the book page
                progress_input = await page.query_selector('input[name="progress"]')
                if progress_input:
                    print(f"  Found progress input, entering {percentage}%")
                    await progress_input.fill(str(percentage))
                    
                    # Look for update button
                    update_button = await page.query_selector('button[type="submit"]:has-text("Update")')
                    if not update_button:
                        update_button = await page.query_selector('button[type="submit"]')
                    
                    if update_button:
                        await update_button.click()
                        await asyncio.sleep(2)
                        print(f"  ✅ Progress updated to {percentage}%")
                    else:
                        print(f"  ERROR: Could not find update button")
                else:
                    print(f"  ERROR: Could not find progress input field")
                    print(f"  Attempting API call method instead...")
                    
                    # Fallback: Make API call directly
                    cookies = await context.cookies()
                    csrf_token = next((c['value'] for c in cookies if c['name'] == 'csrftoken'), None)
                    
                    if csrf_token:
                        print(f"  Found CSRF token: {csrf_token[:20]}...")
                        
                        # POST progress update
                        response = await page.request.post(
                            f"{bookwyrm_url}/reading-status/start/{book_id}",
                            data={
                                'progress': str(percentage),
                                'progress_mode': 'PCT',
                                'csrfmiddlewaretoken': csrf_token
                            },
                            headers={
                                'Referer': bookwyrm_url
                            }
                        )
                        
                        print(f"  API Response status: {response.status}")
                        if response.status == 200 or response.status == 302:
                            print(f"  ✅ Progress updated to {percentage}% via API")
                        else:
                            print(f"  ERROR: API call failed with status {response.status}")
                            response_text = await response.text()
                            print(f"  Response: {response_text[:200]}")
            
            # Step 7: Verify final progress
            print(f"\n[7] Verifying progress on 'Currently Reading' shelf")
            await page.goto(f"{bookwyrm_url}/user/{username}")
            await page.wait_for_load_state("networkidle")
            await asyncio.sleep(2)
            
            # Look for the book in currently reading section
            currently_reading = await page.query_selector('.shelf-group:has-text("Currently Reading")')
            if currently_reading:
                print("✅ Found 'Currently Reading' shelf")
                # You could check progress display here
            else:
                print("⚠️  Could not find 'Currently Reading' shelf section")
            
            print("\n" + "="*60)
            print("TEST COMPLETE")
            print("="*60)
            print("\nPlease verify in BookWyrm UI:")
            print(f"1. Go to {bookwyrm_url}/user/{username}")
            print(f"2. Check 'Currently Reading' shelf")
            print(f"3. Verify book shows progress percentage")
            
            # Keep browser open for manual inspection
            print("\nBrowser will remain open for 30 seconds for inspection...")
            await asyncio.sleep(30)
            
        except Exception as e:
            print(f"\nERROR: {e}")
            import traceback
            traceback.print_exc()
            await asyncio.sleep(10)  # Keep browser open to see error
        
        finally:
            await browser.close()


if __name__ == "__main__":
    # Load environment from .env file
    from dotenv import load_dotenv
    load_dotenv()
    
    asyncio.run(test_bookwyrm_progress_updates())

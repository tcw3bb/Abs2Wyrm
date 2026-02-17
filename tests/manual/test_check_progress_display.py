#!/usr/bin/env python3
"""
Test script to check if progress is actually displayed on BookWyrm after update.
"""
import asyncio
import os
import sys
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.bookwyrm.session import BookWyrmSession
from src.database.encryption import decrypt_password

load_dotenv()


async def check_progress_display():
    """Check if progress is displayed on BookWyrm book page."""
    
    # Get credentials from environment
    domain = os.getenv("BOOKWYRM_DOMAIN", "bookwyrm.social")
    username = os.getenv("BOOKWYRM_USERNAME")
    password_encrypted = os.getenv("BOOKWYRM_PASSWORD")
    
    if not username or not password_encrypted:
        print("❌ Missing BOOKWYRM_USERNAME or BOOKWYRM_PASSWORD in .env")
        return
    
    # Decrypt password (stored as bytes in DB, but .env has it encrypted)
    if isinstance(password_encrypted, str):
        # If it's hex string from .env, convert to bytes first
        password_bytes = bytes.fromhex(password_encrypted)
        password = decrypt_password(password_bytes)
    else:
        password = decrypt_password(password_encrypted)
    
    # Create session
    print(f"🔐 Logging in to {domain} as {username}...")
    session = BookWyrmSession(
        domain=domain,
        username=username,
        password=password,
    )
    
    try:
        await session.login()
        print("✅ Login successful")
        
        # Book ID for Task Force Hammer
        book_id = 1894739
        
        # Fetch book page HTML
        print(f"\n📖 Fetching book page for ID {book_id}...")
        url = f"https://{domain}/book/{book_id}"
        
        async with session._session.get(url) as response:
            html = await response.text()
            
            # Look for progress indicators
            print(f"✅ Fetched page (status: {response.status})")
            print(f"   Page size: {len(html)} bytes")
            
            # Check for progress-related strings
            progress_indicators = [
                'progress',
                'percent',
                'reading',
                'started',
                '22%',
                'readthrough',
                'currently-reading',
            ]
            
            print("\n🔍 Searching for progress indicators:")
            for indicator in progress_indicators:
                count = html.lower().count(indicator.lower())
                if count > 0:
                    print(f"   ✅ '{indicator}': {count} occurrences")
                else:
                    print(f"   ❌ '{indicator}': not found")
            
            # Check user's shelf status
            print(f"\n📚 Fetching user profile page...")
            profile_url = f"https://{domain}/user/{username}"
            
            async with session._session.get(profile_url) as profile_response:
                profile_html = await profile_response.text()
                print(f"✅ Fetched profile (status: {profile_response.status})")
                
                # Look for book on reading shelf
                if str(book_id) in profile_html:
                    print(f"   ✅ Book {book_id} appears on profile page")
                else:
                    print(f"   ❌ Book {book_id} NOT found on profile page")
                
                # Check for progress on profile
                if '22%' in profile_html or '22 %' in profile_html:
                    print(f"   ✅ Progress '22%' visible on profile")
                else:
                    print(f"   ❌ Progress '22%' NOT visible on profile")
            
            # Fetch reading shelf directly
            print(f"\n📚 Fetching reading shelf...")
            shelf_url = f"https://{domain}/user/{username}/books/reading"
            
            async with session._session.get(shelf_url) as shelf_response:
                shelf_html = await shelf_response.text()
                print(f"✅ Fetched reading shelf (status: {shelf_response.status})")
                
                # Look for book on reading shelf
                if 'Task Force Hammer' in shelf_html:
                    print(f"   ✅ 'Task Force Hammer' appears on reading shelf")
                else:
                    print(f"   ❌ 'Task Force Hammer' NOT found on reading shelf")
                
                # Check for progress display
                if '22%' in shelf_html or '22 %' in shelf_html:
                    print(f"   ✅ Progress '22%' visible on reading shelf")
                else:
                    print(f"   ❌ Progress '22%' NOT visible on reading shelf")
                
                # Look for progress bar or percentage display
                if 'progress-bar' in shelf_html or 'progressbar' in shelf_html:
                    print(f"   ✅ Progress bar HTML found")
                else:
                    print(f"   ❌ Progress bar HTML not found")
        
        # Try fetching readthrough data via API (if available)
        print(f"\n🔍 Attempting to fetch readthrough data...")
        readthrough_url = f"https://{domain}/api/v1/readthrough"
        
        try:
            async with session._session.get(readthrough_url) as api_response:
                if api_response.status == 200:
                    data = await api_response.json()
                    print(f"✅ Readthrough API returned: {data}")
                else:
                    print(f"⚠️  Readthrough API returned status {api_response.status}")
        except Exception as e:
            print(f"⚠️  Readthrough API not available: {e}")
        
    finally:
        await session.close()
        print("\n✅ Session closed")


if __name__ == "__main__":
    asyncio.run(check_progress_display())

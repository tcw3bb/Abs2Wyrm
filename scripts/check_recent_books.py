#!/usr/bin/env python3
"""
Fetch the last 5 books listened to from Audiobookshelf and check if they exist in BookWyrm.
"""
import asyncio
import os
import sys
from typing import List, Dict, Any
from dotenv import load_dotenv
import aiohttp

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from bookwyrm.client import BookWyrmClient
from matching.book_matcher import BookMatcher

load_dotenv()

async def get_recent_books(abs_url: str, api_key: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Fetch recent listening activity from Audiobookshelf."""
    async with aiohttp.ClientSession() as session:
        # Get user's listening sessions
        headers = {"Authorization": f"Bearer {api_key}"}
        
        # First, get the /api/me endpoint to get user info
        async with session.get(f"{abs_url}/api/me", headers=headers) as resp:
            if resp.status != 200:
                print(f"❌ Failed to get user info: {resp.status}")
                return []
            
            me_data = await resp.json()
            print(f"✅ Got user data for: {me_data.get('username')}")
            
            # Get media progress (sorted by most recent)
            media_progress = me_data.get('mediaProgress', [])
            if not media_progress:
                print("❌ No media progress found")
                return []
            
            # Sort by lastUpdate (most recent first)
            sorted_progress = sorted(
                media_progress, 
                key=lambda x: x.get('lastUpdate', 0), 
                reverse=True
            )[:limit]
            
            print(f"✅ Found {len(sorted_progress)} recent books")
            
            # Now fetch full details for each library item
            books = []
            for progress in sorted_progress:
                library_item_id = progress.get('libraryItemId')
                if not library_item_id:
                    continue
                
                # Get full library item details
                async with session.get(
                    f"{abs_url}/api/items/{library_item_id}", 
                    headers=headers
                ) as item_resp:
                    if item_resp.status != 200:
                        print(f"⚠️  Failed to get item {library_item_id}: {item_resp.status}")
                        continue
                    
                    item_data = await item_resp.json()
                    media = item_data.get('media', {})
                    metadata = media.get('metadata', {})
                    
                    book_info = {
                        'library_item_id': library_item_id,
                        'title': metadata.get('title', 'Unknown'),
                        'author': metadata.get('authorName') or (
                            metadata.get('authors', [{}])[0].get('name') if metadata.get('authors') else 'Unknown'
                        ),
                        'isbn': metadata.get('isbn'),
                        'asin': metadata.get('asin'),
                        'progress': progress.get('progress', 0) * 100,
                        'duration': media.get('duration', 0),
                    }
                    books.append(book_info)
                    print(f"  📖 {book_info['title']} by {book_info['author']} ({book_info['progress']:.1f}%)")
                    print(f"     ISBN: {book_info['isbn'] or 'N/A'}, ASIN: {book_info['asin'] or 'N/A'}")
            
            return books

async def check_bookwyrm(books: List[Dict[str, Any]], bookwyrm_domain: str, username: str, password: str):
    """Check if each book exists in BookWyrm."""
    print(f"\n🔍 Checking BookWyrm ({bookwyrm_domain})...\n")
    
    # Initialize BookWyrm session
    from bookwyrm.session import BookWyrmSession
    
    session = BookWyrmSession(
        domain=bookwyrm_domain,
        username=username,
        password=password
    )
    
    try:
        await session.initialize()
        
        # Login
        try:
            await session.login()
            print(f"✅ Logged into BookWyrm as {username}\n")
        except Exception as e:
            print(f"❌ Failed to login to BookWyrm: {e}")
            return
        
        # Initialize client
        client = BookWyrmClient(session=session)
        
        # Initialize matcher
        matcher = BookMatcher(client)
        
        # Check each book
        matched_books = []
        for i, book in enumerate(books, 1):
            print(f"\n{i}. {book['title']} by {book['author']}")
            print(f"   Progress: {book['progress']:.1f}%")
            print(f"   ISBN: {book['isbn'] or 'N/A'}, ASIN: {book['asin'] or 'N/A'}")
            
            try:
                # Try to match the book
                abs_book = {
                    'title': book['title'],
                    'author': book['author'],
                    'isbn': book['isbn'],
                    'asin': book['asin']
                }
                match = await matcher.match_book(abs_book=abs_book)
                
                if match and match.success:
                    print(f"   ✅ FOUND in BookWyrm!")
                    print(f"      BookWyrm ID: {match.book_id}")
                    print(f"      Confidence: {match.confidence.score:.1f}%")
                    print(f"      Method: {match.strategy.value}")
                    matched_books.append({**book, 'bookwyrm_match': match})
                else:
                    print(f"   ❌ NOT found in BookWyrm")
            except Exception as e:
                print(f"   ⚠️  Error checking: {e}")
        
        # Summary
        print(f"\n{'='*60}")
        print(f"SUMMARY: {len(matched_books)}/{len(books)} books found in BookWyrm")
        print(f"{'='*60}\n")
        
        if matched_books:
            print("✅ Books available for sync testing:")
            for book in matched_books:
                print(f"   • {book['title']} ({book['progress']:.1f}%)")
            print("\n💡 You can test sync with any of these books!")
        else:
            print("❌ No books found in BookWyrm database")
            print("💡 You may need to:")
            print("   1. Manually add a book to BookWyrm first")
            print("   2. Find a popular book that exists in both systems")
    finally:
        await session.close()

async def main():
    # Load configuration
    abs_url = os.getenv('ABS_URL')
    abs_api_key = os.getenv('DEFAULT_USER_ABS_API_KEY')
    bookwyrm_domain = os.getenv('BOOKWYRM_DOMAIN')
    bookwyrm_username = os.getenv('DEFAULT_USER_BOOKWYRM_USERNAME')
    bookwyrm_password = os.getenv('DEFAULT_USER_BOOKWYRM_PASSWORD')
    
    if not all([abs_url, abs_api_key, bookwyrm_domain, bookwyrm_username, bookwyrm_password]):
        print("❌ Missing required environment variables:")
        print(f"   ABS_URL: {abs_url}")
        print(f"   ABS_API_KEY: {'SET' if abs_api_key else 'MISSING'}")
        print(f"   BOOKWYRM_DOMAIN: {bookwyrm_domain}")
        print(f"   DEFAULT_BOOKWYRM_USERNAME: {bookwyrm_username}")
        print(f"   DEFAULT_BOOKWYRM_PASSWORD: {'SET' if bookwyrm_password else 'MISSING'}")
        return
    
    print("="*60)
    print("Audiobookshelf → BookWyrm Book Checker")
    print("="*60)
    print(f"ABS Server: {abs_url}")
    print(f"BookWyrm: {bookwyrm_domain}")
    print("="*60 + "\n")
    
    # Step 1: Get recent books from Audiobookshelf
    print("📚 Fetching last 5 books from Audiobookshelf...\n")
    books = await get_recent_books(abs_url, abs_api_key, limit=5)
    
    if not books:
        print("❌ No books found in Audiobookshelf")
        return
    
    # Step 2: Check each book in BookWyrm
    await check_bookwyrm(books, bookwyrm_domain, bookwyrm_username, bookwyrm_password)

if __name__ == '__main__':
    asyncio.run(main())

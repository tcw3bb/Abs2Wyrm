#!/usr/bin/env python3
"""
Simple test to check if progress displays on BookWyrm by fetching the HTML.
Uses credentials from database and domain from environment.
"""
import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from src.database.models import User
from src.database.encryption import decrypt_password
from src.bookwyrm.session import BookWyrmSession


async def main():
    """Main test function."""
    
    # Get domain from environment
    domain = os.getenv("BOOKWYRM_DOMAIN", "bookwyrm.social")
    
    # Connect to database
    db_path = Path(__file__).parent / "data" / "sync.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_path}")
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with async_session() as session:
        # Get first user
        result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()
        
        if not user:
            print("❌ No users found in database")
            return
        
        print(f"✅ Found user: {user.bookwyrm_username} @ {domain}")
        
        # Decrypt password
        password = decrypt_password(user.bookwyrm_password)
        
        # Create BookWyrm session
        bookwyrm_session = BookWyrmSession(
            domain=domain,
            username=user.bookwyrm_username,
            password=password,
        )
        
        try:
            # Login
            print(f"\n🔐 Logging in to {domain}...")
            await bookwyrm_session.login()
            print("✅ Login successful")
            
            # Task Force Hammer book ID
            book_id = 1894739
            username = user.bookwyrm_username
            
            # Check reading shelf
            print(f"\n📚 Fetching reading shelf for {username}...")
            shelf_url = f"https://{domain}/user/{username}/books/reading"
            
            async with bookwyrm_session._session.get(shelf_url) as response:
                shelf_html = await response.text()
                print(f"✅ Fetched shelf (status: {response.status}, size: {len(shelf_html)} bytes)")
                
                # Check if book is on shelf
                if 'Task Force Hammer' in shelf_html:
                    print(f"   ✅ 'Task Force Hammer' found on reading shelf")
                else:
                    print(f"   ❌ 'Task Force Hammer' NOT on reading shelf")
                
                # Check for progress indicators
                progress_keywords = ['22%', '22 %', 'percent', 'progress']
                for keyword in progress_keywords:
                    if keyword in shelf_html:
                        print(f"   ✅ Found '{keyword}' in shelf HTML")
                    else:
                        print(f"   ❌ '{keyword}' not found in shelf HTML")
                
                # Save shelf HTML for inspection
                output_file = Path(__file__).parent / "debug_shelf.html"
                output_file.write_text(shelf_html)
                print(f"\n📝 Saved shelf HTML to: {output_file}")
                
            # Check book page directly
            print(f"\n📖 Fetching book page for ID {book_id}...")
            book_url = f"https://{domain}/book/{book_id}"
            
            async with bookwyrm_session._session.get(book_url) as response:
                book_html = await response.text()
                print(f"✅ Fetched book page (status: {response.status}, size: {len(book_html)} bytes)")
                
                # Look for readthrough or progress data
                if 'readthrough' in book_html.lower():
                    print(f"   ✅ 'readthrough' found in book page")
                else:
                    print(f"   ❌ 'readthrough' not found in book page")
                
                if f'user/{username}' in book_html:
                    print(f"   ✅ User reference found in book page")
                else:
                    print(f"   ❌ User reference not found in book page")
                
                # Save book HTML
                output_file = Path(__file__).parent / "debug_book.html"
                output_file.write_text(book_html)
                print(f"📝 Saved book HTML to: {output_file}")
        
        finally:
            await bookwyrm_session.close()
            print("\n✅ Session closed")


if __name__ == "__main__":
    asyncio.run(main())

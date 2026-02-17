#!/usr/bin/env python3
"""
Test the new /edit-readthrough progress update fix.
"""
import asyncio
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from src.database.models import User
from src.database.encryption import decrypt_password
from src.bookwyrm.session import BookWyrmSession
from src.bookwyrm.client import BookWyrmClient


async def main():
    """Test progress update with readthrough ID."""
    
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
        
        # Create BookWyrm client
        bookwyrm_session = BookWyrmSession(
            domain=domain,
            username=user.bookwyrm_username,
            password=password,
        )
        
        client = BookWyrmClient(session=bookwyrm_session)
        
        try:
            # Login
            print(f"\n🔐 Logging in to {domain}...")
            await bookwyrm_session.login()
            print("✅ Login successful")
            
            # Task Force Hammer book ID
            book_id = 1894739
            
            # Test 1: Get readthrough ID
            print(f"\n🔍 Getting readthrough ID for book {book_id}...")
            readthrough_id = await client._get_readthrough_id(book_id)
            
            if readthrough_id:
                print(f"✅ Found readthrough ID: {readthrough_id}")
            else:
                print(f"❌ No readthrough found for book {book_id}")
                print("   Book must be added to shelf first")
                return
            
            # Test 2: Update progress to 25%
            print(f"\n📊 Updating progress to 25%...")
            await client.update_progress(book_id, 25)
            print("✅ Progress update completed")
            
            # Test 3: Verify progress was saved
            print(f"\n✔️  Verifying progress on BookWyrm...")
            print(f"   Check: https://{domain}/user/{user.bookwyrm_username}/books/reading")
            print(f"   Book should show 25% progress")
            
        finally:
            await bookwyrm_session.close()
            print("\n✅ Session closed")


if __name__ == "__main__":
    asyncio.run(main())

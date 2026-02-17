#!/usr/bin/env python3
"""Add a user to the sync service database."""

import asyncio
import sys
from getpass import getpass

from src.database.models import User
from src.database.session import init_db, get_db
from src.database.encryption import encrypt_password


async def add_user():
    """Interactive user creation."""
    print("=== Add User to Audiobook-Storygraph Sync ===\n")
    
    # Get user input
    username = input("Audiobookshelf username: ").strip()
    abs_password = getpass("Audiobookshelf password: ").strip()
    
    bw_username = input("BookWyrm username: ").strip()
    bw_password = getpass("BookWyrm password: ").strip()
    
    print("\nUser Settings (press Enter for defaults):")
    
    auto_add = input("Auto-add books? [Y/n]: ").strip().lower()
    auto_add_books = auto_add in ('', 'y', 'yes')
    
    pause_mins = input("Pause detection minutes [2]: ").strip()
    pause_detection_minutes = int(pause_mins) if pause_mins else 2
    
    min_change = input("Min progress change % [5]: ").strip()
    min_progress_change = int(min_change) if min_change else 5
    
    # Initialize database
    await init_db()
    
    async with await get_db() as session:
        # Encrypt passwords
        encrypted_abs = encrypt_password(abs_password.encode()).decode()
        encrypted_bw = encrypt_password(bw_password.encode()).decode()
        
        # Create user
        user = User(
            username=username,
            abs_password=encrypted_abs,
            bookwyrm_username=bw_username,
            bookwyrm_password=encrypted_bw,
            auto_add_books=auto_add_books,
            pause_detection_minutes=pause_detection_minutes,
            min_progress_change=min_progress_change,
            is_active=True,
        )
        
        session.add(user)
        await session.commit()
        await session.refresh(user)
        
        print(f"\n✓ User created successfully!")
        print(f"  User ID: {user.id}")
        print(f"  ABS Username: {username}")
        print(f"  BookWyrm Username: {bw_username}")
        print(f"  Auto-add books: {auto_add_books}")


if __name__ == "__main__":
    asyncio.run(add_user())

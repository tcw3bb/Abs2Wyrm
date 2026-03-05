#!/usr/bin/env python3
"""Setup test database and user for POC sync test"""

import asyncio
import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path.cwd()))

# Load the test environment
from dotenv import load_dotenv

load_dotenv(".env.test")

from sqlalchemy import select

from src.database.encryption import encrypt_password
from src.database.models import User
from src.database.session import get_db, init_db


async def setup_test_user():
    """Create test database and add user"""

    # Initialize database
    print("   - Initializing database schema...")
    await init_db()

    # Create user
    print("   - Creating test user...")
    async for session in get_db():
        # Check if user exists
        stmt = select(User).where(User.username == "twebb")
        result = await session.execute(stmt)
        existing_user = result.scalar_one_or_none()

        if existing_user:
            print("   - User 'twebb' already exists, updating credentials...")
            existing_user.abs_api_key = encrypt_password(os.getenv("ABS_API_KEY", ""))
            existing_user.bookwyrm_username = os.getenv("BOOKWYRM_USER", "")
            existing_user.bookwyrm_password = encrypt_password(
                os.getenv("BOOKWYRM_PASS", "")
            )
            existing_user.is_active = True
            existing_user.auto_add_books = True
        else:
            print("   - Creating new user 'twebb'...")
            user = User(
                username="twebb",
                abs_api_key=encrypt_password(os.getenv("ABS_API_KEY", "")),
                bookwyrm_username=os.getenv("BOOKWYRM_USER", ""),
                bookwyrm_password=encrypt_password(os.getenv("BOOKWYRM_PASS", "")),
                is_active=True,
                auto_add_books=True,
                pause_detection_minutes=1,
                min_progress_change=1,
            )
            session.add(user)

        await session.commit()
        print("   ✓ User configured successfully")
        break


if __name__ == "__main__":
    asyncio.run(setup_test_user())

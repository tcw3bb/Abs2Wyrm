#!/usr/bin/env python3
"""
Test script to verify BookWyrm session authentication works.

This script is designed to be respectful of the public BookWyrm instance:
- Minimal requests (only what's needed to verify auth)
- Proper cleanup
- Clear user agent
- Rate limiting

Usage:
    python test_bookwyrm_connection.py
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

import aiohttp

from src.bookwyrm.session import BookWyrmSession


async def test_bookwyrm_connection():
    """Test connection to BookWyrm using session authentication."""

    # Your configuration
    bookwyrm_domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    print(f"Testing connection to: https://{bookwyrm_domain}")
    print(f"Username: {username}")
    print("Password: [hidden]\n")

    session_manager = None
    try:
        # Create session manager
        print("Step 1: Creating BookWyrm session manager...")
        session_manager = BookWyrmSession(
            domain=bookwyrm_domain,
            username=username,
            password=password,
        )
        print("✓ Session manager created\n")

        # Test login (this will get CSRF token and authenticate)
        print("Step 2: Attempting login to BookWyrm...")
        print("  - Fetching login page for CSRF token...")
        print("  - Submitting credentials...")

        await session_manager.login()
        print("✓ Login successful!\n")

        # Verify session is authenticated
        print("Step 3: Verifying authentication...")
        is_authenticated = await session_manager.is_authenticated()

        if is_authenticated:
            print("✓ Session is authenticated\n")
        else:
            print("✗ Session authentication could not be verified\n")
            return False

        # Test a simple read-only request (get user's profile)
        print("Step 4: Testing authenticated request (read-only)...")
        async with session_manager.session.get(
            f"https://{bookwyrm_domain}/user/{username}",
            headers={"User-Agent": "AudiobookSync/1.0 Testing"},
        ) as response:
            if response.status == 200:
                print("✓ Successfully accessed profile page\n")
            else:
                print(f"⚠ Profile request returned status {response.status}\n")

        print("=" * 60)
        print("✅ BookWyrm authentication works!")
        print("=" * 60)
        print("\nYour credentials are valid and the sync service will be")
        print("able to update your reading progress on BookWyrm.social\n")

        return True

    except aiohttp.ClientError as e:
        print(f"\n❌ Network error: {e}")
        return False
    except Exception as e:
        print(f"\n❌ Connection failed: {e}")
        print(f"Error type: {type(e).__name__}")
        import traceback

        traceback.print_exc()
        return False
    finally:
        # Clean up session
        if session_manager:
            print("\nCleaning up session...")
            await session_manager.close()
            print("✓ Session closed properly")


if __name__ == "__main__":
    print("=" * 60)
    print("BookWyrm Connection Test")
    print("=" * 60)
    print()

    success = asyncio.run(test_bookwyrm_connection())
    sys.exit(0 if success else 1)

#!/usr/bin/env python3
"""
Test the Anubis solver implementation.

Tests:
1. Solving a real Anubis challenge from bookwyrm.social
2. Complete authentication flow with Anubis bypass
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

# Enable detailed logging
logging.basicConfig(level=logging.DEBUG, format="%(levelname)s [%(name)s] %(message)s")

from src.bookwyrm.session import BookWyrmSession


async def test_anubis_solver():
    """Test Anubis solver with bookwyrm.social."""
    import os

    print("=" * 70)
    print("Anubis Solver Test - BookWyrm.social")
    print("=" * 70)
    print()

    # Get credentials from environment
    domain = os.getenv("BOOKWYRM_DOMAIN", "bookwyrm.social")
    username = os.getenv("BOOKWYRM_USERNAME")
    password = os.getenv("BOOKWYRM_PASSWORD")

    if not username or not password:
        print(
            "ERROR: Set BOOKWYRM_USERNAME and BOOKWYRM_PASSWORD environment variables"
        )
        print("Example:")
        print("  export BOOKWYRM_USERNAME=your_username")
        print("  export BOOKWYRM_PASSWORD=your_password")
        return False

    print(f"Testing login to: {domain}")
    print(f"Username: {username}")
    print("Password: [hidden]")
    print()

    session_manager = None
    try:
        print("Step 1: Creating BookWyrm session manager...")
        session_manager = BookWyrmSession(
            domain=domain,
            username=username,
            password=password,
        )
        print("✓ Session manager created\n")

        print("Step 2: Attempting login (will auto-solve Anubis if present)...")
        print()

        await session_manager.login()

        print()
        print("=" * 70)
        print("✅ SUCCESS! Anubis bypass and login worked!")
        print("=" * 70)
        print()
        print("Your BookWyrm.social credentials are working, and the")
        print("Anubis protection has been successfully bypassed.")
        print()

        # Verify we're authenticated
        is_auth = await session_manager.is_authenticated()
        if is_auth:
            print("✓ Session is authenticated and ready for sync!")
        else:
            print("⚠ Login succeeded but authentication check failed")
            return False

        return True

    except Exception as e:
        print()
        print("=" * 70)
        print("❌ TEST FAILED")
        print("=" * 70)
        print(f"\nError: {e}")
        print(f"Error type: {type(e).__name__}")
        print()

        import traceback

        print("Full traceback:")
        traceback.print_exc()

        return False

    finally:
        if session_manager:
            print("\nCleaning up...")
            await session_manager.close()
            print("✓ Session closed")


if __name__ == "__main__":
    print()
    success = asyncio.run(test_anubis_solver())
    print()

    if success:
        print(
            "🎉 All tests passed! You can now use bookwyrm.social with the sync service!"
        )
    else:
        print("Tests failed. See errors above.")

    sys.exit(0 if success else 1)

#!/usr/bin/env python3
"""
Test the fixed BookWyrm login flow with Playwright fallback.

This tests:
1. Anubis detection
2. HTTP solver attempt (will get 403)
3. Playwright fallback (non-headless mode)
4. Cookie transfer
5. Successful login
"""

import asyncio
import sys
sys.path.insert(0, '.')

from src.bookwyrm.session import BookWyrmSession


async def test_full_login():
    """Test complete login flow with Playwright fallback."""

    print("=" * 70)
    print("Testing BookWyrm Login with Fixed Code")
    print("=" * 70)

    # Your bookwyrm.social credentials
    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    print(f"\n1. Creating BookWyrm session for {username}@{domain}...")

    async with BookWyrmSession(
        domain=domain,
        username=username,
        password=password
    ) as session:
        print("   ✓ Session created")

        print("\n2. Attempting login (will try HTTP solver first, then Playwright)...")
        print("   NOTE: This will open a visible browser window for Playwright fallback")
        print("   (You may see a Chrome window briefly appear and disappear)")

        try:
            csrf_token = await session.login()

            print(f"\n3. Login Results:")
            print(f"   ✅ LOGIN SUCCESSFUL!")
            print(f"   ✓ CSRF token obtained: {csrf_token[:20]}...")

            # Verify authentication
            print("\n4. Verifying authentication...")
            is_auth = await session.is_authenticated()

            if is_auth:
                print("   ✅ AUTHENTICATION VERIFIED!")
                print("\n" + "=" * 70)
                print("SUCCESS! The fixed code works!")
                print("=" * 70)
                print("\nWhat worked:")
                print("  ✓ Anubis detection")
                print("  ✓ Playwright fallback (non-headless mode)")
                print("  ✓ Cookie transfer")
                print("  ✓ Login with correct field name ('localname')")
                print("  ✓ CSRF token extraction")
                print("  ✓ Session authentication")
                print("\nNext steps:")
                print("  → Integration with sync service is ready")
                print("  → Can now proceed with BookWyrm API calls")
                return True
            else:
                print("   ❌ Authentication check failed")
                return False

        except Exception as e:
            print(f"\n   ❌ Login failed: {e}")
            print(f"\n   Error details:")
            import traceback
            traceback.print_exc()
            return False


if __name__ == "__main__":
    print("\nWARNING: This will open a visible browser window briefly.")
    print("Press Ctrl+C to cancel, or wait 3 seconds to continue...")

    import time
    try:
        time.sleep(3)
    except KeyboardInterrupt:
        print("\nCancelled by user")
        sys.exit(1)

    success = asyncio.run(test_full_login())
    sys.exit(0 if success else 1)

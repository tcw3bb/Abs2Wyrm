#!/usr/bin/env python3
"""
Test BookWyrm session against books.infosec.exchange (Anubis-free instance).

This verifies our existing BookWyrmSession code works without any Anubis bypass.
"""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.session import BookWyrmSession


async def test_infosec_exchange():
    """Test that books.infosec.exchange works with our existing code."""

    print("=" * 70)
    print("Testing books.infosec.exchange (Anubis-free BookWyrm instance)")
    print("=" * 70)

    # Test domain
    domain = "books.infosec.exchange"

    print(f"\n1. Initializing session to {domain}...")

    # Create session (don't login yet - we need an account first)
    async with BookWyrmSession(
        domain=domain, username="test", password="test"  # Placeholder  # Placeholder
    ) as session:
        await session.initialize()

        print("   ✓ Session initialized")

        print("\n2. Fetching login page...")
        async with session._session.get(f"https://{domain}/login") as response:
            html = await response.text()

            print(f"   ✓ Got response: {response.status}")
            print(f"   ✓ Content length: {len(html)} bytes")
            print(f"   ✓ Final URL: {response.url}")

            # Debug: Check what we're actually seeing
            if "anubis" in html.lower():
                print("\n   DEBUG: Found 'anubis' in HTML")
                # Find context around 'anubis'
                import re

                matches = re.findall(r".{0,100}anubis.{0,100}", html, re.IGNORECASE)
                for match in matches[:3]:
                    print(f"   Context: {match[:200]}")

            # Check for Anubis
            if "anubis_challenge" in html:
                print("\n   ❌ ANUBIS DETECTED - This shouldn't happen!")
                return False
            print("\n   ✅ NO ANUBIS - Clean login page!")

            # Check for CSRF token
            csrf = session._extract_csrf_from_cookies()
            if csrf:
                print(f"   ✅ CSRF token found in cookies: {csrf[:20]}...")
            else:
                csrf = session._extract_csrf_from_html(html)
                if csrf:
                    print(f"   ✅ CSRF token found in HTML: {csrf[:20]}...")
                else:
                    print("   ❌ No CSRF token found")
                    return False

            # Check for login form
            if 'name="username"' in html and 'name="password"' in html:
                print("   ✅ Login form detected")
            else:
                print("   ❌ Login form not found")
                return False

        print("\n3. Summary:")
        print("   ✅ Instance is accessible")
        print("   ✅ No Anubis protection")
        print("   ✅ Standard Django login form")
        print("   ✅ CSRF tokens working")
        print("\n   🎉 This instance should work perfectly with our existing code!")

        print("\n4. Next Steps:")
        print("   → Request invite at: https://books.infosec.exchange/")
        print(
            "   → Fill out form (answer: 'How many pages are in your favourite book?')"
        )
        print("   → Once you have credentials, test full login with:")
        print(
            f"      BookWyrmSession(domain='{domain}', username='YOUR_USER', password='YOUR_PASS')"
        )

        return True


if __name__ == "__main__":
    success = asyncio.run(test_infosec_exchange())
    sys.exit(0 if success else 1)

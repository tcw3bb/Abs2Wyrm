#!/usr/bin/env python3
"""
Test Playwright Anubis bypass against POC BookWyrm.
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from bookwyrm.anubis_playwright import bypass_anubis_with_playwright


async def test_playwright_bypass():
    """Test Playwright bypass against POC BookWyrm."""
    url = "http://host.docker.internal:8081/login"
    username = "absadmin"
    password = "TestPass123"

    print(f"Testing Playwright bypass to: {url}")
    print(f"Username: {username}")
    print()

    cookies = await bypass_anubis_with_playwright(url, username, password)

    if cookies:
        print(f"✅ SUCCESS! Got {len(cookies)} cookies:")
        for cookie in cookies:
            print(f"  - {cookie.get('name')} (domain={cookie.get('domain')})")
    else:
        print("❌ FAILED - No cookies returned")
        return 1

    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(test_playwright_bypass())
    sys.exit(exit_code)

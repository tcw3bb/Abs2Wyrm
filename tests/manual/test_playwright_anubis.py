#!/usr/bin/env python3
"""
Test if Playwright can bypass Anubis by letting the browser solve it naturally.
"""

import asyncio
import sys

sys.path.insert(0, ".")


async def test_playwright_anubis_bypass():
    """Test Playwright's ability to bypass Anubis."""

    print("=" * 70)
    print("Testing Playwright Anubis Bypass")
    print("=" * 70)

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("❌ Playwright not installed")
        return False

    async with async_playwright() as p:
        print("\n1. Launching browser...")
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Test with books.infosec.exchange
        url = "https://books.infosec.exchange/login"

        print(f"\n2. Navigating to {url}...")
        await page.goto(url, wait_until="networkidle", timeout=30000)

        initial_url = page.url
        print(f"   Initial URL: {initial_url}")

        # Check if we got Anubis
        html = await page.content()
        if "anubis_challenge" in html:
            print("   ✓ Anubis challenge detected (as expected)")

            print("\n3. Waiting for browser to solve Anubis (max 30 seconds)...")
            try:
                # Wait for login form to appear
                await page.wait_for_function(
                    """() => {
                        return document.body.innerText.includes('Username') ||
                               document.body.innerText.includes('Password') ||
                               document.querySelector('input[name="username"]') !== null;
                    }""",
                    timeout=30000,
                )
                print("   ✓ Login form detected!")

                final_url = page.url
                final_html = await page.content()

                print("\n4. Results:")
                print(f"   Final URL: {final_url}")
                print(f"   Anubis still present: {'anubis_challenge' in final_html}")

                if "anubis_challenge" not in final_html:
                    print("\n   ✅ SUCCESS! Playwright bypassed Anubis!")

                    # Get cookies
                    cookies = await context.cookies()
                    print(f"\n5. Cookies obtained: {len(cookies)}")
                    for cookie in cookies:
                        if (
                            "anubis" in cookie["name"].lower()
                            or "csrf" in cookie["name"].lower()
                        ):
                            print(f"   - {cookie['name']}: {cookie['value'][:40]}...")

                    await browser.close()
                    return True
                print("\n   ❌ FAILED: Still seeing Anubis after wait")
                await browser.close()
                return False

            except Exception as e:
                print(f"\n   ❌ Timeout or error: {e}")
                await browser.close()
                return False
        else:
            print("   ℹ No Anubis detected (direct access to login)")
            await browser.close()
            return True


if __name__ == "__main__":
    success = asyncio.run(test_playwright_anubis_bypass())

    if success:
        print("\n" + "=" * 70)
        print("CONCLUSION: Playwright CAN bypass Anubis!")
        print("=" * 70)
        print("\nThis means our existing anubis_playwright.py fallback should work.")
        print("The full login flow would be:")
        print("  1. HTTP-based solver tries first (currently gets 403)")
        print("  2. Falls back to Playwright (this test)")
        print("  3. Playwright solves Anubis and extracts cookies")
        print("  4. Cookies transferred to HTTP session")
        print("  5. Proceed with normal BookWyrm login")
    else:
        print("\n" + "=" * 70)
        print("FAILED: Playwright couldn't bypass Anubis")
        print("=" * 70)

    sys.exit(0 if success else 1)

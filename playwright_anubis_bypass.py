#!/usr/bin/env python3
"""
Use Playwright to solve Anubis by injecting our Python solver.

This approach:
1. Opens browser to get the challenge
2. Uses our Python solver to find the nonce
3. Injects the solution into the page
4. Lets the browser's JavaScript submit it properly
"""

import asyncio
import sys
sys.path.insert(0, '.')

from playwright.async_api import async_playwright
from src.bookwyrm.anubis_solver import AnubisSolver


async def bypass_anubis_with_playwright():
    """Use Playwright with our solver for Anubis bypass."""

    print("Using Playwright to bypass Anubis...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Navigate to login
        print("1. Loading bookwyrm.social/login...")
        await page.goto('https://bookwyrm.social/login')
        await page.wait_for_load_state('networkidle')

        # Check for Anubis
        html = await page.content()

        if 'anubis_challenge' not in html:
            print("✓ No Anubis challenge - got login page directly!")
            cookies = await context.cookies()
            await browser.close()
            return True, cookies

        print("2. Anubis challenge detected!")

        # Extract challenge using our Python solver
        challenge = AnubisSolver.extract_challenge(html)
        if not challenge:
            print("✗ Failed to extract challenge")
            await browser.close()
            return False, None

        print(f"3. Solving challenge (difficulty={challenge.difficulty})...")

        # Solve it with Python (faster than JavaScript!)
        nonce = AnubisSolver.solve_fast(challenge)

        print(f"✓ Solved! Nonce: {nonce}")

        # Now build the pass-challenge URL and navigate to it
        # (Let the browser handle cookies and redirects properly)
        import hashlib
        random_data_bytes = bytes.fromhex(challenge.random_data)
        nonce_str = str(nonce)
        hash_result = hashlib.sha256(random_data_bytes + nonce_str.encode('utf-8')).hexdigest()

        pass_url = (
            f"https://bookwyrm.social/.within.website/x/cmd/anubis/api/pass-challenge?"
            f"id={challenge.challenge_id}"
            f"&response={hash_result}"
            f"&nonce={nonce}"
            f"&redir=https://bookwyrm.social/.within.website/?redir=/login"
            f"&elapsedTime=500"
        )

        print("4. Submitting solution via browser...")
        await page.goto(pass_url)
        await page.wait_for_load_state('networkidle')

        # Check result
        final_url = page.url
        final_html = await page.content()

        print(f"5. Final URL: {final_url}")

        if 'anubis_challenge' not in final_html and 'login' in final_url.lower():
            print("✅ SUCCESS! Anubis bypassed!")
            cookies = await context.cookies()
            await browser.close()
            return True, cookies
        else:
            print("✗ Still seeing Anubis or unexpected page")
            print(f"Page title: {await page.title()}")
            await browser.close()
            return False, None


if __name__ == "__main__":
    success, cookies = asyncio.run(bypass_anubis_with_playwright())

    if success:
        print("\n" + "=" * 70)
        print("COOKIES OBTAINED:")
        print("=" * 70)
        for cookie in cookies or []:
            if 'anubis' in cookie['name'].lower() or 'csrf' in cookie['name'].lower():
                print(f"\n{cookie['name']}:")
                print(f"  Value: {cookie['value'][:80]}...")
                print(f"  Domain: {cookie['domain']}")

    sys.exit(0 if success else 1)

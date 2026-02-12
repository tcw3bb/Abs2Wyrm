#!/usr/bin/env python3
"""
Debug Anubis by watching a real browser solve the challenge.

This script:
1. Opens bookwyrm.social/login in a browser
2. Captures all network requests
3. Shows what endpoints are called
4. Shows cookies being set
5. Lets us see the exact flow
"""

import asyncio
import json
from playwright.async_api import async_playwright


async def debug_anubis():
    """Watch browser solve Anubis and capture network traffic."""

    print("=" * 70)
    print("Anubis Browser Debug - Capturing Network Traffic")
    print("=" * 70)
    print()

    async with async_playwright() as p:
        # Launch browser with visible window
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        # Track network requests
        requests_log = []
        responses_log = []

        async def log_request(request):
            """Log all requests."""
            if 'anubis' in request.url.lower() or 'within.website' in request.url:
                print(f"\n📤 REQUEST: {request.method} {request.url}")
                if request.post_data:
                    print(f"   Body: {request.post_data[:200]}")
                requests_log.append({
                    'method': request.method,
                    'url': request.url,
                    'headers': request.headers,
                    'post_data': request.post_data
                })

        async def log_response(response):
            """Log all responses."""
            if 'anubis' in response.url.lower() or 'within.website' in response.url:
                print(f"\n📥 RESPONSE: {response.status} {response.url}")
                print(f"   Headers: {response.headers}")

                # Try to get response body
                try:
                    body = await response.text()
                    if body:
                        print(f"   Body: {body[:200]}")
                except:
                    pass

                responses_log.append({
                    'status': response.status,
                    'url': response.url,
                    'headers': response.headers
                })

        # Attach listeners
        page.on("request", log_request)
        page.on("response", log_response)

        print("Opening bookwyrm.social/login...")
        print("Watch for Anubis challenge and network traffic below:")
        print("-" * 70)

        # Navigate to login page
        await page.goto('https://bookwyrm.social/login')

        # Wait for page to load
        print("\nWaiting for page to load...")
        await page.wait_for_load_state('networkidle')

        # Check if we got Anubis
        page_content = await page.content()

        if 'anubis' in page_content.lower():
            print("\n🔒 Anubis challenge detected!")
            print("Waiting for JavaScript to solve challenge...")
            print("(This may take a few seconds)")

            # Wait for challenge to be solved (watch for redirect or page change)
            try:
                # Wait up to 30 seconds for Anubis to solve
                await page.wait_for_function(
                    "document.body.innerText.includes('Username') || document.body.innerText.includes('Email')",
                    timeout=30000
                )
                print("\n✅ Challenge appears to be solved!")
            except:
                print("\n⏱️ Timeout waiting for challenge - may still be solving")
        else:
            print("\n✅ No Anubis challenge - got login page directly")

        # Get final cookies
        cookies = await context.cookies()
        print("\n" + "=" * 70)
        print("FINAL COOKIES:")
        print("=" * 70)
        for cookie in cookies:
            if 'anubis' in cookie['name'].lower():
                print(f"\n🍪 {cookie['name']}")
                print(f"   Value: {cookie['value'][:100]}...")
                print(f"   Domain: {cookie['domain']}")
                print(f"   Path: {cookie['path']}")

        # Summary
        print("\n" + "=" * 70)
        print("NETWORK TRAFFIC SUMMARY:")
        print("=" * 70)

        anubis_requests = [r for r in requests_log if 'anubis' in r['url'].lower()]
        print(f"\nTotal Anubis-related requests: {len(anubis_requests)}")

        for i, req in enumerate(anubis_requests, 1):
            print(f"\n{i}. {req['method']} {req['url']}")
            if req['post_data']:
                print(f"   POST Data: {req['post_data'][:200]}")

        print("\n" + "=" * 70)
        print("Press Enter to close browser and see full logs...")
        input()

        # Save detailed logs
        with open('/tmp/anubis_debug.json', 'w') as f:
            json.dump({
                'requests': requests_log,
                'responses': responses_log,
                'cookies': cookies
            }, f, indent=2)

        print(f"\nFull logs saved to: /tmp/anubis_debug.json")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(debug_anubis())

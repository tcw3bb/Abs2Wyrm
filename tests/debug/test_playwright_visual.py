#!/usr/bin/env python3
"""
Use Playwright with visible browser to see what happens during book creation.
This helps us reverse-engineer what the server expects.
"""

import asyncio
import sys

sys.path.insert(0, "/home/twebb/code/Abs2Wyrm")


async def test_visual_book_creation():
    from playwright.async_api import async_playwright

    print("Starting Playwright with visible browser...")
    print("This will show exactly what BookWyrm does during book creation.")
    print()

    async with async_playwright() as p:
        # Launch browser with GUI (WSL can show windows)
        browser = await p.chromium.launch(
            headless=False,
            slow_mo=1000,  # Slow down by 1 second per action so we can see it
        )
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
        )
        page = await context.new_page()

        # Navigate to BookWyrm
        print("1. Loading BookWyrm login page...")
        await page.goto("http://127.0.0.1:8081/login", wait_until="networkidle")

        # Wait for Anubis to solve
        print("2. Waiting for Anubis challenge to solve...")
        try:
            await page.wait_for_selector('input[name="localname"]', timeout=60000)
            print("   ✓ Anubis bypassed, login form visible")
        except Exception as e:
            print(f"   ✗ Timeout waiting for login form: {e}")
            # Save screenshot and HTML for debugging
            await page.screenshot(path="/tmp/anubis_timeout.png")
            html = await page.content()
            with open("/tmp/anubis_timeout.html", "w") as f:
                f.write(html)
            print("   Saved screenshot to /tmp/anubis_timeout.png")
            print("   Saved HTML to /tmp/anubis_timeout.html")
            return

        # Login
        print("3. Logging in...")
        await page.fill('input[name="localname"]', "absadmin")
        await page.fill('input[name="password"]', "TestPass123")

        # Listen for login POST specifically
        login_response = None

        async def capture_login(response):
            nonlocal login_response
            if "/login" in response.url and response.request.method == "POST":
                login_response = response

        page.on("response", capture_login)

        # Click login and wait for navigation (might go to different page)
        await page.click('button[type="submit"]')
        await page.wait_for_load_state("networkidle")
        current_url = page.url
        print(f"   Form submitted, current URL: {current_url}")

        if login_response:
            print(f"   Login POST response: {login_response.status}")
            if login_response.status == 403:
                print("   ✗ Login failed with 403 Forbidden!")
                print("   This confirms the same issue as our Python client!")

        # Check cookies
        cookies = await context.cookies()
        has_session = any(c.get("name") == "sessionid" for c in cookies)
        print(f"   Has sessionid cookie: {has_session}")

        if not has_session:
            print("\n   ⚠ LOGIN FAILED - No sessionid cookie!")
            print("   The Playwright browser has the same login issue.")
            print("   Likely cause: CSRF/Referer headers conflict with Anubis cookies")
            return

        print("   ✓ Login successful with sessionid cookie")

        # Navigate to create-book page
        print("4. Navigating to /create-book...")
        await page.goto("http://127.0.0.1:8081/create-book/", wait_until="networkidle")
        current_url = page.url
        page_title = await page.title()
        print(f"   Current URL: {current_url}")
        print(f"   Page title: {page_title}")

        # Save the page content for inspection
        html = await page.content()
        with open("/tmp/create_book_initial.html", "w") as f:
            f.write(html)
        print("   Saved HTML to /tmp/create_book_initial.html")

        # Check if we need to search first
        if "search" in page_title.lower() or "add book" in page_title.lower():
            print("   Page suggests searching first...")

        await page.goto("http://127.0.0.1:8081/create-book/", wait_until="networkidle")
        print("   ✓ On create-book page")

        # First, inspect what fields are available
        print("\n5. Inspecting form fields on create-book page...")
        all_inputs = await page.query_selector_all("input")
        all_textareas = await page.query_selector_all("textarea")
        all_selects = await page.query_selector_all("select")

        print(f"   Found {len(all_inputs)} input fields:")
        for inp in all_inputs:
            name = await inp.get_attribute("name")
            input_type = await inp.get_attribute("type")
            placeholder = await inp.get_attribute("placeholder")
            if name or placeholder:
                print(
                    f"     - name='{name}', type={input_type}, placeholder='{placeholder}'"
                )

        print(f"\n   Found {len(all_textareas)} textarea fields:")
        for ta in all_textareas:
            name = await ta.get_attribute("name")
            placeholder = await ta.get_attribute("placeholder")
            if name or placeholder:
                print(f"     - name='{name}', placeholder='{placeholder}'")

        print(f"\n   Found {len(all_selects)} select fields:")
        for sel in all_selects:
            name = await sel.get_attribute("name")
            if name:
                print(f"     - name='{name}'")

        # Fill in book details
        print("\n6. Filling in book details...")
        title_field = await page.query_selector('input[name="title"]')
        if not title_field:
            # Try textarea
            title_field = await page.query_selector('textarea[name="title"]')
        if not title_field:
            # Try by ID
            title_field = await page.query_selector("#id_title")

        if title_field:
            await title_field.fill("Playwright Visual Test Book")
            print("   ✓ Filled title field")
        else:
            print("   ✗ ERROR: Could not find title field!")
            await page.screenshot(path="/tmp/create_book_page.png")
            print("   Saved screenshot to /tmp/create_book_page.png")
            return

        # Find the author field - might be different name
        author_field = await page.query_selector('input[name="add_author"]')
        if not author_field:
            author_field = await page.query_selector('input[name="author"]')
        if not author_field:
            print("   ERROR: Could not find author input field!")
            author_fields = await page.query_selector_all('input[type="text"]')
            print(f"   Found {len(author_fields)} text inputs, listing them:")
            for idx, field in enumerate(author_fields):
                name = await field.get_attribute("name")
                placeholder = await field.get_attribute("placeholder")
                print(f"     [{idx}] name={name}, placeholder={placeholder}")
        else:
            await author_field.fill("Playwright Test Author")
            print("   ✓ Filled author field")

        # Fill ISBN if field exists
        isbn_field = await page.query_selector('input[name="isbn_13"]')
        if not isbn_field:
            isbn_field = await page.query_selector('input[name="isbn"]')
        if isbn_field:
            await isbn_field.fill("9781234567890")
            print("   ✓ Filled ISBN field")

        print("\n6. Submitting initial form...")

        # Listen for response
        page.on(
            "response",
            lambda response: print(f"   Response: {response.status} {response.url}"),
        )

        # Submit form
        submit_button = await page.query_selector('button[type="submit"]')
        if submit_button:
            await submit_button.click()
        else:
            print("   ERROR: No submit button found!")
            buttons = await page.query_selector_all("button")
            print(f"   Found {len(buttons)} buttons total")

        # Wait a bit to see what happens
        await page.wait_for_timeout(2000)

        current_url = page.url
        print(f"\n7. After submit, current URL: {current_url}")

        # Check if we're on confirm page
        page_content = await page.content()
        if "confirm" in page_content.lower() or "parent_work" in page_content:
            print("   ✓ Got confirmation page")

            # Look for hidden fields or additional form fields
            print("\n8. Checking confirmation form fields...")
            all_inputs = await page.query_selector_all("input")
            for inp in all_inputs:
                name = await inp.get_attribute("name")
                input_type = await inp.get_attribute("type")
                value = await inp.get_attribute("value")
                if name:
                    print(
                        f"     {name} (type={input_type}): {value[:50] if value else 'empty'}"
                    )

            # Submit confirmation
            print("\n9. Submitting confirmation...")
            confirm_button = await page.query_selector('button[type="submit"]')
            if confirm_button:
                await confirm_button.click()
                await page.wait_for_timeout(2000)
                final_url = page.url
                print(f"   Final URL: {final_url}")

                if "/book/" in final_url:
                    print(f"   ✓ SUCCESS! Created book, redirected to: {final_url}")
                else:
                    print("   ✗ Not redirected to book page")
                    print(f"   Page title: {await page.title()}")
        else:
            print("   ✗ Not on confirmation page")
            print(f"   Page title: {await page.title()}")

        print("\n10. Keeping browser open for 10 seconds so you can inspect...")
        await page.wait_for_timeout(10000)

        await browser.close()
        print("✓ Browser closed")


if __name__ == "__main__":
    asyncio.run(test_visual_book_creation())

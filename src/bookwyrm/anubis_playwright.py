"""
Playwright-based Anubis bypass for when HTTP-only approach fails.

This module provides a fallback mechanism using Playwright to:
1. Let the browser handle Anubis challenges naturally
2. Extract cookies after successful auth
3. Transfer cookies to the main HTTP session
"""

import logging
from typing import Optional, Dict

logger = logging.getLogger(__name__)


async def bypass_anubis_with_playwright(
    url: str,
    username: str,
    password: str
) -> Optional[Dict[str, str]]:
    """
    Use Playwright to bypass Anubis and get authenticated cookies.

    Args:
        url: The URL to access (e.g., https://bookwyrm.social/login)
        username: BookWyrm username
        password: BookWyrm password

    Returns:
        Dict of cookie name -> value if successful, None otherwise
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.error("Playwright not installed - cannot use browser bypass")
        return None

    logger.info("Using Playwright browser to bypass Anubis...")

    try:
        async with async_playwright() as p:
            # Launch non-headless browser (some instances block headless)
            # Use stealth mode to avoid detection
            browser = await p.chromium.launch(
                headless=False,
                args=['--disable-blink-features=AutomationControlled']
            )
            context = await browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            )
            page = await context.new_page()

            # Navigate and wait for Anubis to solve
            logger.debug(f"Loading {url}")
            await page.goto(url, wait_until='networkidle', timeout=30000)

            # Wait for either login form or Anubis to finish
            try:
                # Wait up to 15 seconds for challenge to solve
                # Note: BookWyrm uses "localname" not "username"
                await page.wait_for_function(
                    """() => {
                        return document.body.innerText.includes('Username') ||
                               document.body.innerText.includes('Password') ||
                               document.querySelector('input[name="localname"]') !== null ||
                               document.querySelector('input[name="password"]') !== null;
                    }""",
                    timeout=15000
                )
                logger.info("✓ Anubis challenge solved by browser")
            except:
                logger.warning("Timeout waiting for Anubis - may still be solving")

            # Check if we have the login form now
            html = await page.content()

            # BookWyrm uses "localname" not "username"
            if 'name="localname"' in html or 'name="csrfmiddlewaretoken"' in html:
                logger.info("✓ Got login page - Anubis bypassed!")

                # Extract all cookies
                cookies = await context.cookies()
                cookie_dict = {}

                for cookie in cookies:
                    cookie_dict[cookie['name']] = cookie['value']
                    if 'anubis' in cookie['name'].lower():
                        logger.debug(f"Got Anubis cookie: {cookie['name']}")

                await browser.close()
                return cookie_dict
            else:
                logger.error("Did not get login page after Anubis")
                await browser.close()
                return None

    except Exception as e:
        logger.error(f"Playwright bypass failed: {e}")
        return None

"""
Playwright-based Anubis bypass for when HTTP-only approach fails.

This module provides a fallback mechanism using Playwright to:
1. Let the browser handle Anubis challenges naturally
2. Extract cookies after successful auth
3. Transfer cookies to the main HTTP session
"""

import asyncio
import logging
from typing import Any

from src.utils.ssrf_protection import SSRFProtectionError, validate_url

logger = logging.getLogger(__name__)

# Global lock to prevent multiple Playwright instances running concurrently
_playwright_lock = asyncio.Lock()


async def bypass_anubis_with_playwright(
    url: str, username: str, password: str
) -> list[dict[str, Any]] | None:
    """
    Use Playwright to bypass Anubis and get authenticated cookies.

    Args:
        url: The URL to access (e.g., https://bookwyrm.social/login)
        username: BookWyrm username
        password: BookWyrm password

    Returns:
        List of cookie dicts with name, value, domain, path, etc. if successful, None otherwise
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.error("Playwright not installed - cannot use browser bypass")
        return None

    logger.info("Using Playwright browser to bypass Anubis...")

    # Acquire lock to prevent multiple browser instances
    async with _playwright_lock:
        logger.debug("Acquired Playwright lock, launching browser...")

        try:
            async with async_playwright() as p:
                # Launch headless browser with stealth args for Docker compatibility
                # Use args to make headless less detectable
                browser = await p.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                        "--disable-software-rasterizer",
                    ],
                )
                context = await browser.new_context(
                    viewport={"width": 1920, "height": 1080},
                    user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                )
                page = await context.new_page()

                # Validate URL against SSRF before navigating
                try:
                    validate_url(url)
                except SSRFProtectionError as e:
                    logger.error(
                        f"URL validation failed for Playwright navigation: {e}"
                    )
                    await browser.close()
                    return None

                # Navigate and wait for Anubis to solve
                logger.debug(f"Loading {url}")
                await page.goto(url, wait_until="networkidle", timeout=30000)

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
                        timeout=15000,
                    )
                    logger.info("✓ Anubis challenge solved by browser")
                except Exception as e:
                    logger.warning(
                        f"Timeout waiting for Anubis - may still be solving: {e}"
                    )

                # Check if we have the login form now
                html = await page.content()

                # BookWyrm uses "localname" not "username"
                if 'name="localname"' in html or 'name="csrfmiddlewaretoken"' in html:
                    logger.info("✓ Got login page - Anubis bypassed!")

                    # Extract all cookies (return full cookie objects with domain/path)
                    cookies = await context.cookies()
                    logger.info(f"Got {len(cookies)} cookies from Playwright:")

                    # Convert Playwright Cookie TypedDict to regular dict for type safety
                    cookie_list: list[dict[str, Any]] = []
                    for cookie in cookies:
                        name = cookie.get("name", "")
                        domain = cookie.get("domain", "")
                        path = cookie.get("path", "/")
                        logger.info(f"  Cookie: {name} (domain={domain}, path={path})")
                        cookie_list.append(dict(cookie))  # Convert TypedDict to dict

                    await browser.close()
                    return cookie_list
                logger.error("Did not get login page after Anubis")
                await browser.close()
                return None

        except Exception as e:
            logger.error(f"Playwright bypass failed: {e}")
            return None

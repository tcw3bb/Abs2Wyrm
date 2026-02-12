"""
BookWyrm session manager.

Handles authentication, CSRF token management, and session persistence
for BookWyrm's Django form-based authentication system.
"""

import logging
import re
from typing import Optional

import aiohttp
from bs4 import BeautifulSoup
from lxml import etree

from src.bookwyrm.exceptions import (
    AuthenticationError,
    CSRFError,
    SessionExpiredError,
)
from src.database.encryption import decrypt_session, encrypt_session

logger = logging.getLogger(__name__)


class BookWyrmSession:
    """
    Manages BookWyrm session authentication.

    Handles login, CSRF token extraction, session persistence,
    and automatic re-authentication on session expiration.
    """

    def __init__(
        self,
        domain: str,
        username: str,
        password: str,
        session_data: Optional[bytes] = None,
    ):
        """
        Initialize BookWyrm session manager.

        Args:
            domain: BookWyrm domain (e.g., 'bookwyrm.example.com')
            username: BookWyrm username
            password: BookWyrm password
            session_data: Encrypted session cookie data (optional)
        """
        self.domain = domain
        self.username = username
        self.password = password
        self.base_url = f"https://{domain}"
        self._session: Optional[aiohttp.ClientSession] = None
        self._csrf_token: Optional[str] = None
        self._encrypted_session = session_data

    async def __aenter__(self) -> "BookWyrmSession":
        """Async context manager entry."""
        await self.initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()

    async def initialize(self) -> None:
        """Initialize aiohttp session with proper headers."""
        if self._session is None:
            # Set User-Agent to appear as a normal browser
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.5",
                "DNT": "1",
            }
            self._session = aiohttp.ClientSession(headers=headers)
            # Try to restore session from encrypted data
            if self._encrypted_session:
                await self._restore_session()

    async def close(self) -> None:
        """Close aiohttp session."""
        if self._session:
            await self._session.close()
            self._session = None

    async def login(self) -> str:
        """
        Authenticate with BookWyrm.

        Detects and solves Anubis challenges if present before proceeding with login.

        Returns:
            CSRF token for subsequent requests.

        Raises:
            AuthenticationError: If login fails.
            CSRFError: If CSRF token cannot be extracted.
        """
        if not self._session:
            await self.initialize()

        try:
            # Step 0: Check for and solve Anubis challenge if present
            from src.bookwyrm.anubis_solver import AnubisSession

            login_url = f"{self.base_url}/login"
            anubis_solved = await AnubisSession.solve_and_authenticate(
                self._session, login_url
            )

            # If HTTP-based solver failed, try Playwright as fallback
            if not anubis_solved:
                logger.warning("HTTP Anubis solver failed, trying Playwright fallback...")
                from src.bookwyrm.anubis_playwright import bypass_anubis_with_playwright

                cookies = await bypass_anubis_with_playwright(
                    login_url, self.username, self.password
                )

                if cookies:
                    # Transfer cookies to our HTTP session
                    logger.info("✓ Got cookies from Playwright, transferring to HTTP session")
                    from http.cookies import SimpleCookie
                    from yarl import URL

                    cookie_obj = SimpleCookie()
                    for name, value in cookies.items():
                        cookie_obj[name] = value

                    self._session.cookie_jar.update_cookies(cookie_obj, response_url=URL(login_url))
                    logger.info("✓ Anubis bypassed via Playwright")
                else:
                    raise AuthenticationError("Failed to bypass Anubis (both HTTP and Playwright failed)")

            # Step 1: GET /login to obtain CSRF token
            logger.debug(f"Getting login page from {self.base_url}/login")
            async with self._session.get(login_url) as response:
                response.raise_for_status()
                html = await response.text()

                # Check if we still got an Anubis page (shouldn't happen)
                if "anubis" in html.lower() and "making sure you're not a bot" in html.lower():
                    raise AuthenticationError(
                        "Still seeing Anubis challenge after solving - may need to retry"
                    )

                # Extract CSRF token from cookies (preferred method)
                self._csrf_token = self._extract_csrf_from_cookies()

                # Fallback: Extract from HTML if not in cookies
                if not self._csrf_token:
                    self._csrf_token = self._extract_csrf_from_html(html)

                if not self._csrf_token:
                    raise CSRFError("Failed to extract CSRF token from login page")

                logger.debug("Successfully extracted CSRF token")

            # Step 2: POST credentials with CSRF token
            # Note: BookWyrm uses "localname" not "username" for the login field
            login_data = {
                "localname": self.username,
                "password": self.password,
                "csrfmiddlewaretoken": self._csrf_token,
            }

            # Add headers that Django/BookWyrm expects
            login_headers = {
                "Referer": f"{self.base_url}/login",
                "Origin": self.base_url,
                "Content-Type": "application/x-www-form-urlencoded",
            }

            logger.debug(f"Posting login credentials for user: {self.username}")
            async with self._session.post(
                f"{self.base_url}/login",
                data=login_data,
                headers=login_headers,
                allow_redirects=False,  # Handle redirects manually
            ) as response:
                # Django typically redirects on successful login
                if response.status not in (200, 302):
                    raise AuthenticationError(
                        f"Login failed with status {response.status}"
                    )

                # Check if we got a session cookie
                session_cookie = self._get_session_cookie()
                if not session_cookie:
                    raise AuthenticationError(
                        "Login failed: No session cookie received"
                    )

                logger.info(f"Successfully logged in as {self.username}")

                # Update CSRF token after login (may have changed)
                self._csrf_token = self._extract_csrf_from_cookies()

                return self._csrf_token

        except aiohttp.ClientError as e:
            logger.error(f"HTTP error during login: {e}")
            raise AuthenticationError(f"Login request failed: {e}") from e
        except Exception as e:
            logger.error(f"Unexpected error during login: {e}")
            raise AuthenticationError(f"Login failed: {e}") from e

    async def is_authenticated(self) -> bool:
        """
        Check if session is still authenticated.

        Returns:
            True if authenticated, False otherwise.
        """
        if not self._session or not self._get_session_cookie():
            return False

        try:
            # Try to access a protected endpoint
            async with self._session.get(f"{self.base_url}/") as response:
                # If we're redirected to /login, session expired
                if "/login" in str(response.url):
                    logger.warning("Session expired (redirected to login)")
                    return False

                # 401 also indicates expired session
                if response.status == 401:
                    logger.warning("Session expired (401 Unauthorized)")
                    return False

                return True

        except Exception as e:
            logger.error(f"Error checking authentication status: {e}")
            return False

    async def refresh_if_needed(self) -> None:
        """
        Check authentication status and re-login if needed.

        Raises:
            AuthenticationError: If re-login fails.
        """
        if not await self.is_authenticated():
            logger.info("Session expired, re-authenticating...")
            await self.login()

    def get_csrf_token(self) -> Optional[str]:
        """
        Get current CSRF token.

        Returns:
            CSRF token or None if not available.
        """
        return self._csrf_token

    async def get_encrypted_session(self) -> bytes:
        """
        Get encrypted session cookie for database storage.

        Returns:
            Encrypted session cookie data.

        Raises:
            SessionExpiredError: If no session cookie exists.
        """
        session_cookie = self._get_session_cookie()
        if not session_cookie:
            raise SessionExpiredError("No session cookie to encrypt")

        # Serialize all cookies to string
        cookie_str = "; ".join(
            [f"{cookie.key}={cookie.value}" for cookie in self._session.cookie_jar]
        )
        return encrypt_session(cookie_str)

    async def _restore_session(self) -> None:
        """
        Restore session from encrypted cookie data.

        Raises:
            SessionExpiredError: If session cannot be restored.
        """
        try:
            cookie_str = decrypt_session(self._encrypted_session)
            if not cookie_str:
                return

            # Parse cookie string and add to session
            for cookie_pair in cookie_str.split("; "):
                if "=" in cookie_pair:
                    key, value = cookie_pair.split("=", 1)
                    self._session.cookie_jar.update_cookies(
                        {key: value}, response_url=self.base_url
                    )

            logger.debug("Session restored from encrypted data")

            # Verify session is still valid
            if not await self.is_authenticated():
                logger.warning("Restored session is expired")
                self._encrypted_session = None

        except Exception as e:
            logger.error(f"Failed to restore session: {e}")
            self._encrypted_session = None

    def _extract_csrf_from_cookies(self) -> Optional[str]:
        """
        Extract CSRF token from session cookies.

        Returns:
            CSRF token or None if not found.
        """
        if not self._session:
            return None

        for cookie in self._session.cookie_jar:
            if cookie.key == "csrftoken":
                return cookie.value

        return None

    def _extract_csrf_from_html(self, html: str) -> Optional[str]:
        """
        Extract CSRF token from HTML form (fallback method).

        Args:
            html: HTML content containing CSRF token.

        Returns:
            CSRF token or None if not found.
        """
        try:
            # Use lxml parser with security settings for safer HTML parsing
            # lxml is more secure and prevents XXE attacks
            parser = etree.HTMLParser(
                recover=False,  # Don't try to recover from errors
                no_network=True  # Don't fetch external resources
            )
            soup = BeautifulSoup(html, "lxml", features="xml")
            csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
            if csrf_input and csrf_input.get("value"):
                return csrf_input["value"]

            # Fallback: regex pattern
            pattern = r'name=["\']csrfmiddlewaretoken["\'] value=["\']([^"\']+)["\']'
            match = re.search(pattern, html)
            if match:
                return match.group(1)

            return None

        except Exception as e:
            logger.error(f"Failed to extract CSRF from HTML: {e}")
            return None

    def _get_session_cookie(self) -> Optional[str]:
        """
        Get session cookie value.

        Returns:
            Session cookie value or None if not found.
        """
        if not self._session:
            return None

        # Django typically uses 'sessionid' cookie
        for cookie in self._session.cookie_jar:
            if cookie.key == "sessionid":
                return cookie.value

        return None

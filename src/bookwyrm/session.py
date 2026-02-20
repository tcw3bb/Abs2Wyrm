"""
BookWyrm session manager.

Handles authentication, CSRF token management, and session persistence
for BookWyrm's Django form-based authentication system.

Supports both in-memory and database-backed session storage.
"""

import json
import logging
import re
from typing import Any, cast

import aiohttp
from bs4 import BeautifulSoup, Tag
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from yarl import URL

from src.bookwyrm.exceptions import (
    AuthenticationError,
    CSRFError,
    SessionExpiredError,
)
from src.database.encryption import decrypt_password, decrypt_session, encrypt_session

logger = logging.getLogger(__name__)


class BookWyrmSession:
    """
    Manages BookWyrm session authentication.

    Handles login, CSRF token extraction, session persistence,
    and automatic re-authentication on session expiration.

    Supports two modes:
    1. In-memory: Pass domain, username, password (and optional session_data)
    2. Database-backed: Also pass user_id and db_session for persistent storage
    """

    def __init__(
        self,
        domain: str | None = None,
        username: str = "",
        password: str = "",
        session_data: bytes | None = None,
        user_id: int | None = None,
        db_session: AsyncSession | None = None,
        base_url: str | None = None,  # Backwards compatibility
        session_timeout_hours: int = 24,  # For DB mode
    ):
        """
        Initialize BookWyrm session manager.

        Args:
            domain: BookWyrm domain (e.g., 'bookwyrm.example.com')
            username: BookWyrm username
            password: BookWyrm password (plain text for in-memory, encrypted for DB mode)
            session_data: Encrypted session cookie data (optional, for in-memory mode)
            user_id: Database user ID (optional, enables DB-backed mode)
            db_session: SQLAlchemy async session (optional, required for DB mode)
            base_url: Alternative to domain - full URL (e.g., 'https://bookwyrm.example.com')
            session_timeout_hours: Hours before session expires (default: 24, for DB mode)
        """
        # Handle backwards compatibility: base_url parameter
        if base_url and not domain:
            # Strip protocol and trailing slash to get clean domain
            domain = base_url.replace("https://", "").replace("http://", "").rstrip("/")
            self.base_url = base_url.rstrip("/")
            self.domain = domain
        elif domain:
            # Strip protocol if present (support both "example.com" and "http://example.com")
            clean_domain = (
                domain.replace("https://", "").replace("http://", "").rstrip("/")
            )
            self.domain = clean_domain

            # Preserve protocol if provided, default to https
            if domain.startswith("http://"):
                self.base_url = f"http://{clean_domain}"
            elif domain.startswith("https://"):
                self.base_url = f"https://{clean_domain}"
            else:
                # No protocol specified, default to https
                self.base_url = f"https://{clean_domain}"
        else:
            raise ValueError("Either domain or base_url must be provided")

        self.username = username
        self.password = password
        self.user_id = user_id
        self.db_session = db_session
        self.session_timeout_hours = session_timeout_hours
        self._session: aiohttp.ClientSession | None = None
        self._csrf_token: str | None = None
        self._encrypted_session = session_data
        self._authenticated = False
        self._is_db_mode = user_id is not None and db_session is not None

    async def __aenter__(self) -> "BookWyrmSession":
        """Async context manager entry."""
        await self.initialize()
        return self

    async def __aexit__(
        self, exc_type: type, exc_val: BaseException, exc_tb: object
    ) -> None:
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
            # Use unsafe=True to allow cookies from IP addresses (needed for local testing)
            cookie_jar = aiohttp.CookieJar(unsafe=True)
            self._session = aiohttp.ClientSession(
                headers=headers, cookie_jar=cookie_jar
            )

            # Try to restore session from encrypted data (in-memory mode)
            if self._encrypted_session:
                await self._restore_session()
            # Or load from database (DB mode)
            elif self._is_db_mode:
                await self._load_session_from_db()

    async def close(self) -> None:
        """Close aiohttp session."""
        if self._session:
            await self._session.close()
            self._session = None

    # Alias for backwards compatibility with tests
    async def _initialize_session(self) -> None:
        """Alias for initialize() - backwards compatibility."""
        await self.initialize()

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
            logger.debug(f"Login URL: {login_url} (base_url={self.base_url})")
            anubis_solved = await AnubisSession.solve_and_authenticate(
                self._session, login_url
            )

            # If HTTP-based solver failed, try Playwright as fallback
            if not anubis_solved:
                logger.warning(
                    "HTTP Anubis solver failed, trying Playwright fallback..."
                )
                from src.bookwyrm.anubis_playwright import bypass_anubis_with_playwright

                cookies = await bypass_anubis_with_playwright(
                    login_url, self.username, self.password
                )

                if cookies:
                    # Transfer cookies to our HTTP session
                    logger.info(
                        "✓ Got cookies from Playwright, transferring to HTTP session"
                    )
                    from http.cookies import SimpleCookie

                    from yarl import URL

                    # Playwright returns list of cookie dicts with name, value, domain, path, etc.
                    # aiohttp's cookie jar needs cookies set with SimpleCookie and response_url
                    # The response_url determines which domains/paths the cookies apply to

                    login_url_obj = URL(login_url)
                    simple_cookie = SimpleCookie()

                    for cookie in cookies:
                        name = cookie.get("name", "")
                        value = cookie.get("value", "")
                        domain = cookie.get("domain", "")
                        path = cookie.get("path", "/")

                        # Set the cookie in SimpleCookie format
                        simple_cookie[name] = value
                        # Set domain and path attributes on the Morsel
                        simple_cookie[name]["domain"] = domain
                        simple_cookie[name]["path"] = path

                        if "anubis" in name.lower() or name == "csrftoken":
                            logger.debug(
                                f"Transferring cookie: {name} (domain={domain}, path={path})"
                            )

                    # Update the cookie jar with all cookies from the login URL
                    self._session.cookie_jar.update_cookies(  # type: ignore[union-attr]
                        simple_cookie, response_url=login_url_obj
                    )

                    logger.info(
                        f"✓ Anubis bypassed via Playwright ({len(cookies)} cookies transferred)"
                    )
                else:
                    raise AuthenticationError(
                        "Failed to bypass Anubis (both HTTP and Playwright failed)"
                    )

            # Step 1: GET /login to obtain CSRF token
            logger.debug(f"Getting login page from {self.base_url}/login")
            async with self._session.get(login_url) as response:  # type: ignore[union-attr]
                response.raise_for_status()
                html = await response.text()

                # Check if we still got an Anubis page (shouldn't happen)
                if (
                    "anubis" in html.lower()
                    and "making sure you're not a bot" in html.lower()
                ):
                    raise AuthenticationError(
                        "Still seeing Anubis challenge after solving - may need to retry"
                    )

                # Extract CSRF token from cookies (preferred method)
                # This is especially important after Playwright bypass, which provides the cookie
                self._csrf_token = self._extract_csrf_from_cookies()

                # Fallback: Extract from HTML if not in cookies
                # NOTE: If we used Playwright, we should already have cookie CSRF token
                # Don't override it with HTML token as Django requires them to match!
                if not self._csrf_token:
                    self._csrf_token = self._extract_csrf_from_html(html)

                if not self._csrf_token:
                    raise CSRFError("Failed to extract CSRF token from login page")

                logger.debug(
                    f"Successfully extracted CSRF token (from {'cookies' if self._extract_csrf_from_cookies() else 'HTML'})"
                )

            # Step 2: POST credentials with CSRF token
            # Note: BookWyrm uses "localname" not "username" for the login field

            # Decrypt password if in DB mode (stored encrypted)
            actual_password = self.password
            if self._is_db_mode:
                actual_password = decrypt_password(self.password)  # type: ignore[arg-type]

            login_data = {
                "localname": self.username,
                "password": actual_password,
                "csrfmiddlewaretoken": self._csrf_token,
            }

            # Django expects form-encoded POST
            # Django CSRF protection requires Referer header
            login_headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": f"{self.base_url}/login",
                "Origin": self.base_url,
            }

            logger.debug(f"Posting login credentials for user: {self.username}")
            async with self._session.post(  # type: ignore[union-attr]
                f"{self.base_url}/login/",  # Django requires trailing slash
                data=login_data,
                headers=login_headers,
                allow_redirects=False,
            ) as response:
                # Django typically redirects on successful login
                if response.status not in (200, 302):
                    # Log response body for debugging
                    response_text = await response.text()
                    logger.error(
                        f"Login failed with status {response.status}. "
                        f"Response body (first 500 chars): {response_text[:500]}"
                    )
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

                # Mark as authenticated
                self._authenticated = True

                # Update CSRF token after login (may have changed)
                self._csrf_token = self._extract_csrf_from_cookies()

                # Save session to database if in DB mode
                if self._is_db_mode:
                    await self._save_session_to_db()

                return self._csrf_token  # type: ignore[return-value]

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
            self._authenticated = False
            return False

        try:
            # Try to access a protected endpoint
            async with self._session.get(f"{self.base_url}/") as response:
                # If we're redirected to /login, session expired
                if "/login" in str(response.url):
                    logger.warning("Session expired (redirected to login)")
                    self._authenticated = False
                    return False

                # 401 also indicates expired session
                if response.status == 401:
                    logger.warning("Session expired (401 Unauthorized)")
                    self._authenticated = False
                    return False

                self._authenticated = True
                return True

        except Exception as e:
            logger.error(f"Error checking authentication status: {e}")
            self._authenticated = False
            return False

    async def is_session_valid(self) -> bool:
        """
        Test if session is still valid by making a lightweight API call.

        This is the primary method for checking session validity - simpler
        and more reliable than tracking timestamps in the database.

        Returns:
            True if session is valid, False if expired/invalid.
        """
        return await self.is_authenticated()

    async def ensure_session(self) -> None:
        """
        Ensure we have a valid session, re-authenticating if needed.

        This is the recommended method to call before API requests.
        Tests session validity with a lightweight API call and automatically
        re-authenticates if the session has expired.

        Raises:
            AuthenticationError: If authentication fails.
        """
        if not await self.is_session_valid():
            logger.info("Session expired, re-authenticating...")
            await self.login()

    async def refresh_if_needed(self) -> None:
        """
        Check authentication status and re-login if needed.

        Alias for ensure_session() for backward compatibility.

        Raises:
            AuthenticationError: If re-login fails.
        """
        await self.ensure_session()

    async def ensure_authenticated(self) -> None:
        """
        Ensure session is authenticated, re-login if needed.

        Alias for ensure_session() for backward compatibility.
        Should be called before making API requests.

        Raises:
            AuthenticationError: If authentication fails.
        """
        await self.ensure_session()

    def get_csrf_token(self) -> str | None:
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
            [f"{cookie.key}={cookie.value}" for cookie in self._session.cookie_jar]  # type: ignore[union-attr]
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
                    self._session.cookie_jar.update_cookies(  # type: ignore[union-attr]
                        {key: value}, response_url=URL(self.base_url)
                    )

            logger.debug("Session restored from encrypted data")

            # Verify session is still valid
            if not await self.is_authenticated():
                logger.warning("Restored session is expired")
                self._encrypted_session = None

        except Exception as e:
            logger.error(f"Failed to restore session: {e}")
            self._encrypted_session = None

    async def _load_session_from_db(self) -> None:
        """Load encrypted session cookies from database (DB mode only)."""
        if not self._is_db_mode or not self.db_session:
            return

        try:
            from src.database.models import User

            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            session_blob = cast(bytes | None, user.bookwyrm_session) if user else None
            if user is not None and session_blob is not None:
                session_data = decrypt_session(session_blob)
                if session_data and self._session:
                    cookies = json.loads(session_data)
                    for name, value in cookies.items():
                        self._session.cookie_jar.update_cookies({name: value})
                    logger.info(f"Loaded session for user {self.username}")
                    self._authenticated = True
        except Exception as e:
            logger.warning(f"Failed to load session from DB: {e}")
            self._authenticated = False

    async def _save_session_to_db(self) -> None:
        """Save encrypted session cookies to database (DB mode only)."""
        if not self._is_db_mode or not self.db_session or not self._session:
            return

        try:
            from src.database.models import User

            cookies = {}
            for cookie in self._session.cookie_jar:
                cookies[cookie.key] = cookie.value

            session_data = json.dumps(cookies)
            encrypted = encrypt_session(session_data)

            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            if user:
                cast(Any, user).bookwyrm_session = encrypted
                await self.db_session.commit()
                logger.info(f"Saved session for user {self.username}")
        except Exception as e:
            logger.error(f"Failed to save session to DB: {e}")
            await self.db_session.rollback()

    def _extract_csrf_from_cookies(self) -> str | None:
        """
        Extract CSRF token from session cookies.

        Returns:
            CSRF token or None if not found.
        """
        if not self._session:
            return None

        for cookie in self._session.cookie_jar:
            if cookie.key == "csrftoken":
                return str(cookie.value)

        return None

    def _extract_csrf_from_html(self, html: str) -> str | None:
        """
        Extract CSRF token from HTML form (fallback method).

        Args:
            html: HTML content containing CSRF token.

        Returns:
            CSRF token or None if not found.
        """
        try:
            # Use lxml parser for safer HTML parsing
            # lxml prevents XXE attacks
            soup = BeautifulSoup(html, "lxml")
            csrf_input = soup.find("input", {"name": "csrfmiddlewaretoken"})
            if isinstance(csrf_input, Tag):
                value = csrf_input.get("value")
                if value and isinstance(value, str):
                    return value

            # Fallback: regex pattern
            pattern = r'name=["\']csrfmiddlewaretoken["\'] value=["\']([^"\']+)["\']'
            match = re.search(pattern, html)
            if match:
                return match.group(1)

            return None

        except Exception as e:
            logger.error(f"Failed to extract CSRF from HTML: {e}")
            return None

    def _get_session_cookie(self) -> str | None:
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
                return str(cookie.value)

        return None

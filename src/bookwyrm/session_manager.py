"""
BookWyrm session manager.

Handles Django session-based authentication with CSRF token management.
Automatically re-authenticates when sessions expire.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Optional

import aiohttp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.bookwyrm.exceptions import (
    AuthenticationError,
    CSRFError,
    SessionExpiredError,
)
from src.database.encryption import decrypt_password, decrypt_session, encrypt_session
from src.database.models import User

logger = logging.getLogger(__name__)


class BookWyrmSession:
    """
    BookWyrm session manager with Django authentication.

    Manages session cookies, CSRF tokens, and automatic re-login.
    """

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        user_id: int,
        db_session: AsyncSession,
        session_timeout_hours: int = 24,
    ):
        """
        Initialize BookWyrm session manager.

        Args:
            base_url: BookWyrm base URL (e.g., https://bookwyrm.example.com)
            username: BookWyrm username
            password: BookWyrm password (encrypted)
            user_id: Database user ID
            db_session: SQLAlchemy async session
            session_timeout_hours: Hours before session expires (default: 24)
        """
        self.base_url = base_url.rstrip("/")
        self.username = username
        self._encrypted_password = password
        self.user_id = user_id
        self.db_session = db_session
        self.session_timeout_hours = session_timeout_hours
        self._session: Optional[aiohttp.ClientSession] = None
        self._authenticated = False

    async def __aenter__(self):
        """Async context manager entry."""
        await self._initialize_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    async def _initialize_session(self) -> None:
        """Initialize aiohttp session and load stored cookies."""
        if self._session is None:
            self._session = aiohttp.ClientSession()

        # Load session from database
        await self._load_session_from_db()

    async def _load_session_from_db(self) -> None:
        """Load encrypted session cookies from database."""
        try:
            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            if user and user.bookwyrm_session:
                session_data = decrypt_session(user.bookwyrm_session)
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
        """Save encrypted session cookies to database."""
        try:
            if not self._session:
                return

            cookies = {}
            for cookie in self._session.cookie_jar:
                cookies[cookie.key] = cookie.value

            session_data = json.dumps(cookies)
            encrypted = encrypt_session(session_data)

            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            if user:
                user.bookwyrm_session = encrypted
                await self.db_session.commit()
                logger.info(f"Saved session for user {self.username}")
        except Exception as e:
            logger.error(f"Failed to save session to DB: {e}")
            await self.db_session.rollback()

    def get_csrf_token(self) -> Optional[str]:
        """
        Extract CSRF token from cookies.

        Returns:
            CSRF token string or None if not found.
        """
        if not self._session:
            return None

        for cookie in self._session.cookie_jar:
            if cookie.key == "csrftoken":
                return cookie.value
        return None

    async def login(self) -> None:
        """
        Authenticate with BookWyrm using Django session login.

        Performs:
        1. GET /login to obtain CSRF token
        2. POST /login with credentials and CSRF token
        3. Store session cookies in database (encrypted)

        Raises:
            AuthenticationError: If login fails
            CSRFError: If CSRF token cannot be obtained
        """
        if not self._session:
            await self._initialize_session()

        try:
            # Step 1: GET login page to get CSRF token
            login_url = f"{self.base_url}/login"
            async with self._session.get(login_url) as response:
                if response.status != 200:
                    raise AuthenticationError(
                        f"Failed to load login page: {response.status}"
                    )

            # Extract CSRF token
            csrf_token = self.get_csrf_token()
            if not csrf_token:
                raise CSRFError("CSRF token not found in cookies")

            logger.debug(f"Obtained CSRF token for {self.username}")

            # Step 2: POST login with credentials
            password = decrypt_password(self._encrypted_password)
            login_data = {
                "localname": self.username,
                "password": password,
                "csrfmiddlewaretoken": csrf_token,
            }

            # Django CSRF protection requires Referer and Origin headers
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": login_url,
                "Origin": self.base_url,
            }

            async with self._session.post(
                login_url, data=login_data, headers=headers, allow_redirects=False
            ) as response:
                # Django redirects to home on successful login (302)
                if response.status in (200, 302):
                    self._authenticated = True
                    logger.info(f"Successfully authenticated {self.username}")
                    await self._save_session_to_db()
                    # Set session expiration on successful login
                    await self.update_session_activity()
                elif response.status == 401:
                    raise AuthenticationError("Invalid username or password")
                else:
                    raise AuthenticationError(
                        f"Login failed with status {response.status}"
                    )

        except aiohttp.ClientError as e:
            logger.error(f"Network error during login: {e}")
            raise AuthenticationError(f"Network error: {e}") from e

    async def is_authenticated(self) -> bool:
        """
        Check if session is still valid.

        Makes a simple GET request to verify session validity.

        Returns:
            True if authenticated, False otherwise.
        """
        if not self._authenticated or not self._session:
            return False

        try:
            # Try to access user profile (requires authentication)
            test_url = f"{self.base_url}/user/{self.username}"
            async with self._session.get(test_url) as response:
                # 200 = authenticated, 302/401 = not authenticated
                if response.status == 200:
                    return True
                elif response.status in (302, 401):
                    logger.info(f"Session expired for {self.username}")
                    self._authenticated = False
                    return False
                else:
                    # Uncertain, assume valid
                    return True
        except Exception as e:
            logger.warning(f"Error checking authentication: {e}")
            return False

    async def refresh_session(self) -> None:
        """
        Refresh session by re-authenticating.

        Called automatically when session expiration is detected.

        Raises:
            SessionExpiredError: If re-authentication fails
        """
        logger.info(f"Refreshing session for {self.username}")
        try:
            self._authenticated = False
            await self.login()
        except AuthenticationError as e:
            raise SessionExpiredError(f"Failed to refresh session: {e}") from e

    async def ensure_authenticated(self) -> None:
        """
        Ensure session is authenticated, re-login if needed.

        Checks both authentication status and session expiration.
        Should be called before making API requests.

        Raises:
            AuthenticationError: If authentication fails
        """
        # Check if session is expired first
        if await self.is_session_expired():
            logger.info(f"Session expired for {self.username}, refreshing")
            await self.refresh_session()
        elif not await self.is_authenticated():
            await self.refresh_session()
        else:
            # Session is valid, update activity timestamp
            await self.update_session_activity()

    async def update_session_activity(self) -> None:
        """
        Update last activity timestamp and session expiration time.

        Should be called on every authenticated request to keep session alive.
        Updates both last_activity_at and recalculates session_expires_at.

        Raises:
            Exception: If database update fails
        """
        try:
            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            if user:
                now = datetime.utcnow()
                user.last_activity_at = now
                user.session_expires_at = now + timedelta(hours=self.session_timeout_hours)
                await self.db_session.commit()
                logger.debug(
                    f"Updated session activity for {self.username}, "
                    f"expires at {user.session_expires_at}"
                )
        except Exception as e:
            logger.error(f"Failed to update session activity: {e}")
            await self.db_session.rollback()
            raise

    async def is_session_expired(self) -> bool:
        """
        Check if session has expired based on database timestamp.

        Returns:
            True if session is expired or expiration time not set, False otherwise.
        """
        try:
            stmt = select(User).where(User.id == self.user_id)
            result = await self.db_session.execute(stmt)
            user = result.scalar_one_or_none()

            if not user or not user.session_expires_at:
                # No expiration set, consider expired
                return True

            now = datetime.utcnow()
            is_expired = now >= user.session_expires_at

            if is_expired:
                logger.info(
                    f"Session expired for {self.username} "
                    f"(expired at {user.session_expires_at})"
                )

            return is_expired
        except Exception as e:
            logger.error(f"Error checking session expiration: {e}")
            # On error, assume expired for safety
            return True

    @staticmethod
    async def cleanup_expired_sessions(db_session: AsyncSession) -> int:
        """
        Cleanup expired sessions by clearing session data.

        This is a background task that should run periodically to:
        1. Find all users with expired sessions
        2. Clear their bookwyrm_session data
        3. Set session_expires_at to NULL

        Args:
            db_session: SQLAlchemy async session

        Returns:
            Number of sessions cleaned up
        """
        try:
            now = datetime.utcnow()

            # Find users with expired sessions
            stmt = select(User).where(
                User.session_expires_at.isnot(None),
                User.session_expires_at <= now
            )
            result = await db_session.execute(stmt)
            expired_users = result.scalars().all()

            count = 0
            for user in expired_users:
                user.bookwyrm_session = None
                user.session_expires_at = None
                count += 1
                logger.info(f"Cleaned up expired session for user {user.username}")

            await db_session.commit()
            logger.info(f"Cleaned up {count} expired sessions")
            return count

        except Exception as e:
            logger.error(f"Failed to cleanup expired sessions: {e}")
            await db_session.rollback()
            raise

    async def close(self) -> None:
        """Close aiohttp session."""
        if self._session:
            await self._session.close()
            self._session = None
            logger.debug(f"Closed session for {self.username}")

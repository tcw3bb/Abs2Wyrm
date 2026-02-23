"""
BookWyrm API client.

Handles book search, shelf management, and progress updates
using BookWyrm's form-based API with session authentication.
"""

import logging
from typing import TYPE_CHECKING

import aiohttp

from src.bookwyrm.book_creator import BookCreatorMixin
from src.bookwyrm.exceptions import RateLimitError, SessionExpiredError
from src.bookwyrm.progress import ProgressMixin
from src.bookwyrm.search import SearchMixin
from src.bookwyrm.session import BookWyrmSession
from src.bookwyrm.shelf_operations import ShelfMixin
from src.constants import (
    BOOKWYRM_RATE_LIMIT_CAPACITY,
    BOOKWYRM_RATE_LIMIT_REFILL_RATE,
)
from src.utils.rate_limiter import RateLimiter

if TYPE_CHECKING:
    from src.database.models import User

logger = logging.getLogger(__name__)


class BookWyrmClient(SearchMixin, ShelfMixin, ProgressMixin, BookCreatorMixin):
    """
    BookWyrm API client with session-based authentication.

    Provides methods for searching books, adding to shelves, and updating
    reading progress using form-based POST requests with CSRF tokens.
    """

    def __init__(self, session: BookWyrmSession):
        """
        Initialize BookWyrm client.

        Args:
            session: Authenticated BookWyrm session.
        """
        self.session = session
        # 30 requests/minute = 0.5 requests/second
        self.rate_limiter = RateLimiter(
            capacity=BOOKWYRM_RATE_LIMIT_CAPACITY,
            refill_rate=BOOKWYRM_RATE_LIMIT_REFILL_RATE,
            name="BookWyrmClient",
        )

    @classmethod
    def from_user(
        cls,
        user: "User",
        bookwyrm_domain: str,
        base_url: str | None = None,
    ) -> "BookWyrmClient":
        """
        Create a BookWyrmClient from a User instance.

        Args:
            user: User instance with BookWyrm credentials.
            bookwyrm_domain: Domain of the BookWyrm instance (e.g., bookwyrm.social).
            base_url: Optional full base URL (e.g., http://bookwyrm.local:8081).
                     If provided, overrides domain for URL construction.

        Returns:
            Configured BookWyrmClient instance with authenticated session.

        Raises:
            ValueError: If user is missing required BookWyrm credentials.
            EncryptionError: If password decryption fails.

        Example:
            >>> from src.config import get_settings
            >>> settings = get_settings()
            >>> client = BookWyrmClient.from_user(
            ...     user, settings.bookwyrm_domain, settings.bookwyrm_base_url
            ... )
        """
        from src.database.encryption import EncryptionError, decrypt_password

        try:
            # Validate credentials exist
            if not user.bookwyrm_username or not user.bookwyrm_password:
                raise ValueError(
                    f"User {user.id} ({user.username}) has incomplete BookWyrm credentials"
                )

            # Decrypt password
            bookwyrm_password = decrypt_password(bytes(user.bookwyrm_password))
            bookwyrm_username = str(user.bookwyrm_username)

            # Create session
            bookwyrm_session = BookWyrmSession(
                domain=bookwyrm_domain if not base_url else None,
                base_url=base_url,
                username=bookwyrm_username,
                password=bookwyrm_password,
            )

            # Create and return client
            client = cls(session=bookwyrm_session)

            logger.debug(f"Created BookWyrmClient for user {user.id} ({user.username})")
            return client

        except EncryptionError as e:
            logger.error(
                f"Failed to decrypt BookWyrm credentials for user {user.id} "
                f"({user.username}): {e}"
            )
            raise
        except Exception as e:
            logger.error(
                f"Failed to create BookWyrmClient for user {user.id} "
                f"({user.username}): {e}",
                exc_info=True,
            )
            raise

    async def _handle_response_errors(
        self,
        response: aiohttp.ClientResponse,
    ) -> None:
        """
        Handle HTTP response errors.

        Args:
            response: HTTP response to check.

        Raises:
            SessionExpiredError: If session expired (401).
            RateLimitError: If rate limited (429).
            aiohttp.ClientResponseError: For other HTTP errors.
        """
        if response.status == 401:
            logger.warning("Session expired (401), need re-authentication")
            raise SessionExpiredError("Session expired")

        if response.status == 429:
            retry_after = response.headers.get("Retry-After", "60")
            try:
                retry_after_int = int(retry_after)
            except ValueError:
                retry_after_int = 60

            logger.warning(f"Rate limited (429), retry after {retry_after_int}s")
            raise RateLimitError(
                "Rate limit exceeded",
                retry_after=retry_after_int,
            )

        response.raise_for_status()

"""BookWyrm shelf management operations."""

import logging
from typing import TYPE_CHECKING

from src.bookwyrm.exceptions import SessionExpiredError
from src.utils.retry import retry_async

if TYPE_CHECKING:
    import aiohttp

    from src.bookwyrm.session import BookWyrmSession
    from src.utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class ShelfMixin:
    """Mixin providing shelf management functionality.

    Requires the following attributes on the class:
        session: BookWyrmSession - Authenticated session
        rate_limiter: RateLimiter - Rate limiter instance
        _handle_response_errors: Method to handle HTTP errors
    """

    # Type hints for mixin - these are provided by the main class
    session: "BookWyrmSession"
    rate_limiter: "RateLimiter"

    async def _handle_response_errors(self, response: "aiohttp.ClientResponse") -> None:
        """Handle HTTP response errors. Implemented by main class."""

    async def add_to_shelf(
        self,
        book_id: int,
        shelf_name: str = "reading",
        start_date: str | None = None,
    ) -> None:
        """
        Add book to reading shelf.

        Args:
            book_id: BookWyrm book ID.
            shelf_name: Shelf name (default: "reading").
            start_date: Optional start date in YYYY-MM-DD format.
                Defaults to today if not provided.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Adding book {book_id} to shelf: {shelf_name}")

        async def _add() -> None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if csrf_token is None:
                raise SessionExpiredError("No CSRF token available")

            # BookWyrm uses book_id in URL path, not form data
            url = f"{self.session.base_url}/reading-status/start/{book_id}"
            data = {
                "csrfmiddlewaretoken": csrf_token,
            }

            # Add start date if provided
            if start_date:
                data["start_date"] = start_date

            # Django CSRF protection requires Referer header
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": self.session.base_url,
            }

            async with self.session._session.post(  # type: ignore[union-attr]
                url,
                data=data,
                headers=headers,
            ) as response:
                await self._handle_response_errors(response)
                logger.info(f"Successfully added book {book_id} to {shelf_name}")

        await retry_async(_add, max_attempts=3)

    async def mark_finished(
        self,
        book_id: int,
        finish_date: str | None = None,
        start_date: str | None = None,
    ) -> None:
        """
        Mark book as finished.

        Args:
            book_id: BookWyrm book ID.
            finish_date: Optional finish date in YYYY-MM-DD format.
                Defaults to today if not provided.
            start_date: Optional start date in YYYY-MM-DD format.
                Needed if book was never added to shelf.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Marking book {book_id} as finished")

        async def _finish() -> None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if csrf_token is None:
                raise SessionExpiredError("No CSRF token available")

            # BookWyrm uses book_id in URL path, not form data
            url = f"{self.session.base_url}/reading-status/finish/{book_id}"
            data = {
                "csrfmiddlewaretoken": csrf_token,
            }

            # Add start date if provided (needed for books that skip "reading" state)
            if start_date:
                data["start_date"] = start_date

            # Add finish date if provided
            if finish_date:
                data["finish_date"] = finish_date

            # Django CSRF protection requires Referer header
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": self.session.base_url,
            }

            async with self.session._session.post(  # type: ignore[union-attr]
                url,
                data=data,
                headers=headers,
            ) as response:
                await self._handle_response_errors(response)
                logger.info(f"Successfully marked book {book_id} as finished")

        await retry_async(_finish, max_attempts=3)

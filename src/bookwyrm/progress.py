"""BookWyrm reading progress tracking."""

import logging
import re
from typing import TYPE_CHECKING

from src.bookwyrm.exceptions import SessionExpiredError
from src.utils.retry import retry_async

if TYPE_CHECKING:
    import aiohttp

    from src.bookwyrm.session import BookWyrmSession
    from src.utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class ProgressMixin:
    """Mixin providing progress tracking functionality.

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

    async def update_progress(
        self,
        book_id: int,
        percentage: int,
    ) -> None:
        """
        Update reading progress using /edit-readthrough endpoint.

        Args:
            book_id: BookWyrm book ID.
            percentage: Reading progress (0-100).

        Raises:
            ValueError: If percentage not in range 0-100 or no readthrough found.
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        if not 0 <= percentage <= 100:
            raise ValueError(f"Percentage must be 0-100, got {percentage}")

        logger.info(f"Updating book {book_id} progress to {percentage}%")

        async def _update() -> None:
            # Get readthrough ID for this book
            readthrough_id = await self._get_readthrough_id(book_id)

            if readthrough_id is None:
                logger.warning(
                    f"No readthrough found for book {book_id}. "
                    "Book must be added to shelf before updating progress."
                )
                raise ValueError(f"No readthrough found for book {book_id}")

            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if csrf_token is None:
                raise SessionExpiredError("No CSRF token available")

            # Use /edit-readthrough to update existing readthrough's progress
            url = f"{self.session.base_url}/edit-readthrough"
            data = {
                "id": str(readthrough_id),
                "book": str(book_id),
                "progress": str(percentage),
                "progress_mode": "PCT",
                "csrfmiddlewaretoken": csrf_token,
            }

            # Django CSRF protection requires Referer header
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": self.session.base_url,
            }

            async with self.session._session.post(  # type: ignore[union-attr]
                url,
                data=data,
                headers=headers,
                allow_redirects=False,  # Don't follow redirects
            ) as response:
                body = await response.text()
                logger.info(f"Progress update: status={response.status}")
                logger.info(f"  URL: {url}")
                logger.info(f"  Readthrough ID: {readthrough_id}")
                logger.info(
                    f"  Response body preview: {body[:500] if body else '(empty)'}"
                )
                logger.info(
                    f"  Location header: {response.headers.get('Location', 'None')}"
                )
                await self._handle_response_errors(response)
                logger.info(
                    f"Successfully updated book {book_id} "
                    f"(readthrough {readthrough_id}) to {percentage}%"
                )

        await retry_async(_update, max_attempts=3)

    async def _get_readthrough_id(self, book_id: int) -> int | None:
        """
        Get the readthrough ID for a book on the user's reading shelf.

        Args:
            book_id: BookWyrm book ID.

        Returns:
            Readthrough ID if found, None otherwise.
        """
        logger.debug(f"Getting readthrough ID for book {book_id}")

        try:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            # Fetch book page to extract readthrough ID
            url = f"{self.session.base_url}/book/{book_id}"

            async with self.session._session.get(url) as response:  # type: ignore[union-attr]
                if response.status != 200:
                    logger.warning(f"Failed to fetch book page: {response.status}")
                    return None

                html = await response.text()

                # Look for edit_readthrough modal ID in HTML
                # Pattern: id="edit_readthrough_<readthrough_id>"
                match = re.search(r'id="edit_readthrough_(\d+)"', html)

                if match:
                    readthrough_id = int(match.group(1))
                    logger.debug(
                        f"Found readthrough ID {readthrough_id} for book {book_id}"
                    )
                    return readthrough_id
                logger.debug(f"No readthrough found for book {book_id}")
                return None

        except Exception as e:
            logger.error(f"Error getting readthrough ID: {e}")
            return None

"""BookWyrm book search operations."""

import logging
from typing import TYPE_CHECKING

from src.bookwyrm.models import BookWyrmBook
from src.bookwyrm.parsers import (
    parse_book,
    parse_search_results,
    parse_search_results_array,
)
from src.utils.retry import retry_async

if TYPE_CHECKING:
    import aiohttp

    from src.bookwyrm.session import BookWyrmSession
    from src.utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class SearchMixin:
    """Mixin providing book search functionality.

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

    async def search_book(
        self,
        title: str,
        author: str | None = None,
    ) -> list[BookWyrmBook]:
        """
        Search for books on BookWyrm.

        Args:
            title: Book title to search.
            author: Optional author name (not used in query - BookWyrm search
                   doesn't handle combined title+author queries well).
                   Author matching is done by the fuzzy matcher instead.

        Returns:
            List of matching BookWyrmBook objects.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        # NOTE: Only search by title. BookWyrm's search engine returns empty
        # results when combining title + author (e.g., "Leviathan Wakes James S. A. Corey"
        # returns [], but "Leviathan Wakes" returns multiple results).
        # Author matching is handled by the fuzzy matcher in book_matcher.py.
        query = title

        logger.info(f"Searching BookWyrm for: {query}")

        async def _search() -> list[BookWyrmBook]:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            url = f"{self.session.base_url}/search.json"
            params = {"q": query, "type": "book"}

            async with self.session._session.get(url, params=params) as response:  # type: ignore[union-attr]
                await self._handle_response_errors(response)
                data = await response.json()

                # BookWyrm search API returns array directly, not dict with "results"
                if isinstance(data, list):
                    books = parse_search_results_array(data)
                else:
                    # Fallback for dict format (in case API changes)
                    books = parse_search_results(data)

                logger.info(f"Found {len(books)} books for query: {query}")
                return books

        return await retry_async(_search, max_attempts=3)  # type: ignore[no-any-return]

    async def get_book_by_isbn(self, isbn: str) -> BookWyrmBook | None:
        """
        Lookup book by ISBN.

        Args:
            isbn: ISBN-13 or ISBN-10.

        Returns:
            BookWyrmBook if found, None otherwise.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Looking up book by ISBN: {isbn}")

        async def _lookup() -> BookWyrmBook | None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            url = f"{self.session.base_url}/isbn/{isbn}.json"

            async with self.session._session.get(url) as response:  # type: ignore[union-attr]
                if response.status == 404:
                    logger.warning(f"Book not found for ISBN: {isbn}")
                    return None

                await self._handle_response_errors(response)
                data = await response.json()

                if isinstance(data, list):
                    if not data:
                        logger.warning(f"Empty result for ISBN: {isbn}")
                        return None
                    books = parse_search_results_array(data)
                    if books:
                        book = books[0]  # Take first result
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book
                    return None
                # Fallback for dict format
                book = parse_book(data)
                logger.info(f"Found book: {book.title} (ID: {book.id})")
                return book

        return await retry_async(_lookup, max_attempts=3)  # type: ignore[no-any-return]

    async def get_book_by_openlibrary_id(
        self, openlibrary_id: str
    ) -> BookWyrmBook | None:
        """
        Lookup book by OpenLibrary ID.

        Args:
            openlibrary_id: OpenLibrary ID (e.g., OL56973184M).

        Returns:
            BookWyrmBook if found, None otherwise.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Looking up book by OpenLibrary ID: {openlibrary_id}")

        async def _lookup() -> BookWyrmBook | None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            # Try OpenLibrary book endpoint
            url = f"{self.session.base_url}/book/{openlibrary_id}.json"

            async with self.session._session.get(url) as response:  # type: ignore[union-attr]
                if response.status == 404:
                    logger.warning(
                        f"Book not found for OpenLibrary ID: {openlibrary_id}"
                    )
                    return None

                await self._handle_response_errors(response)
                data = await response.json()

                # Parse book data
                if isinstance(data, dict):
                    book = parse_book(data)
                    logger.info(f"Found book: {book.title} (ID: {book.id})")
                    return book
                if isinstance(data, list) and data:
                    books = parse_search_results_array(data)
                    if books:
                        book = books[0]
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book

                logger.warning(f"Empty result for OpenLibrary ID: {openlibrary_id}")
                return None

        return await retry_async(_lookup, max_attempts=3)  # type: ignore[no-any-return]

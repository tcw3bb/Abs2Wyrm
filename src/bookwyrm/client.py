"""
BookWyrm API client.

Handles book search, shelf management, and progress updates
using BookWyrm's form-based API with session authentication.
"""

import asyncio
import logging
import time
from typing import Optional

import aiohttp

from src.bookwyrm.exceptions import RateLimitError, SessionExpiredError
from src.bookwyrm.models import BookWyrmBook
from src.bookwyrm.session import BookWyrmSession
from src.constants import (
    BOOKWYRM_RATE_LIMIT_CAPACITY,
    BOOKWYRM_RATE_LIMIT_REFILL_RATE,
)
from src.utils.retry import retry_async

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter.

    Implements token bucket algorithm to limit request rate.
    Tokens are refilled continuously based on refill rate.
    """

    def __init__(self, capacity: int, refill_rate: float):
        """
        Initialize rate limiter.

        Args:
            capacity: Maximum number of tokens (burst capacity).
            refill_rate: Tokens refilled per second.
        """
        self.capacity = capacity
        self.tokens = float(capacity)
        self.refill_rate = refill_rate
        self.last_refill = time.time()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        """
        Acquire a token, waiting if necessary.

        Refills tokens based on elapsed time and waits if no tokens
        are available.
        """
        async with self._lock:
            now = time.time()
            elapsed = now - self.last_refill

            # Refill tokens based on elapsed time
            self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
            self.last_refill = now

            # Wait if no tokens available
            if self.tokens < 1:
                wait_time = (1 - self.tokens) / self.refill_rate
                logger.debug(
                    f"Rate limit reached, waiting {wait_time:.2f}s "
                    f"(tokens: {self.tokens:.2f}/{self.capacity})"
                )
                await asyncio.sleep(wait_time)
                self.tokens = 0
                self.last_refill = time.time()
            else:
                self.tokens -= 1
                logger.debug(
                    f"Token acquired (remaining: {self.tokens:.2f}/" f"{self.capacity})"
                )


class BookWyrmClient:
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
        )

    async def search_book(
        self,
        title: str,
        author: Optional[str] = None,
    ) -> list[BookWyrmBook]:
        """
        Search for books on BookWyrm.

        Args:
            title: Book title to search.
            author: Optional author name to refine search.

        Returns:
            List of matching BookWyrmBook objects.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        # Build search query
        query = title
        if author:
            query = f"{title} {author}"

        logger.info(f"Searching BookWyrm for: {query}")

        async def _search() -> list[BookWyrmBook]:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            url = f"{self.session.base_url}/search.json"
            params = {"q": query, "type": "book"}

            async with self.session._session.get(url, params=params) as response:
                await self._handle_response_errors(response)
                data = await response.json()

                # BookWyrm search API returns array directly, not dict with "results"
                if isinstance(data, list):
                    books = self._parse_search_results_array(data)
                else:
                    # Fallback for dict format (in case API changes)
                    books = self._parse_search_results(data)

                logger.info(f"Found {len(books)} books for query: {query}")
                return books

        return await retry_async(_search, max_attempts=3)

    async def get_book_by_isbn(self, isbn: str) -> Optional[BookWyrmBook]:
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

        async def _lookup() -> Optional[BookWyrmBook]:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            url = f"{self.session.base_url}/isbn/{isbn}.json"

            async with self.session._session.get(url) as response:
                if response.status == 404:
                    logger.warning(f"Book not found for ISBN: {isbn}")
                    return None

                await self._handle_response_errors(response)
                data = await response.json()

                # ISBN endpoint returns array with single result
                if isinstance(data, list):
                    if not data:
                        logger.warning(f"Empty result for ISBN: {isbn}")
                        return None
                    books = self._parse_search_results_array(data)
                    if books:
                        book = books[0]  # Take first result
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book
                    return None
                else:
                    # Fallback for dict format
                    book = self._parse_book(data)
                    logger.info(f"Found book: {book.title} (ID: {book.id})")
                    return book

        return await retry_async(_lookup, max_attempts=3)

    async def get_book_by_openlibrary_id(
        self, openlibrary_id: str
    ) -> Optional[BookWyrmBook]:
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

        async def _lookup() -> Optional[BookWyrmBook]:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            # Try OpenLibrary book endpoint
            url = f"{self.session.base_url}/book/{openlibrary_id}.json"

            async with self.session._session.get(url) as response:
                if response.status == 404:
                    logger.warning(
                        f"Book not found for OpenLibrary ID: {openlibrary_id}"
                    )
                    return None

                await self._handle_response_errors(response)
                data = await response.json()

                # Parse book data
                if isinstance(data, dict):
                    book = self._parse_book(data)
                    logger.info(f"Found book: {book.title} (ID: {book.id})")
                    return book
                elif isinstance(data, list) and data:
                    books = self._parse_search_results_array(data)
                    if books:
                        book = books[0]
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book

                logger.warning(f"Empty result for OpenLibrary ID: {openlibrary_id}")
                return None

        return await retry_async(_lookup, max_attempts=3)

    async def add_to_shelf(
        self,
        book_id: int,
        shelf_name: str = "reading",
        start_date: Optional[str] = None,
    ) -> None:
        """
        Add book to reading shelf.

        Args:
            book_id: BookWyrm book ID.
            shelf_name: Shelf name (default: "reading").
            start_date: Optional start date in YYYY-MM-DD format. Defaults to today if not provided.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Adding book {book_id} to shelf: {shelf_name}")

        async def _add() -> None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if not csrf_token:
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

            async with self.session._session.post(
                url,
                data=data,
                headers=headers,
            ) as response:
                await self._handle_response_errors(response)
                logger.info(f"Successfully added book {book_id} to {shelf_name}")

        await retry_async(_add, max_attempts=3)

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
            
            if not readthrough_id:
                logger.warning(
                    f"No readthrough found for book {book_id}. "
                    "Book must be added to shelf before updating progress."
                )
                raise ValueError(f"No readthrough found for book {book_id}")
            
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if not csrf_token:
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

            async with self.session._session.post(
                url,
                data=data,
                headers=headers,
                allow_redirects=False,  # Don't follow redirects
            ) as response:
                body = await response.text()
                logger.info(f"Progress update: status={response.status}")
                logger.info(f"  URL: {url}")
                logger.info(f"  Readthrough ID: {readthrough_id}")
                logger.info(f"  Response body preview: {body[:500] if body else '(empty)'}")
                logger.info(f"  Location header: {response.headers.get('Location', 'None')}")
                await self._handle_response_errors(response)
                logger.info(
                    f"Successfully updated book {book_id} "
                    f"(readthrough {readthrough_id}) to {percentage}%"
                )

        await retry_async(_update, max_attempts=3)

    async def mark_finished(
        self,
        book_id: int,
        finish_date: Optional[str] = None,
        start_date: Optional[str] = None,
    ) -> None:
        """
        Mark book as finished.

        Args:
            book_id: BookWyrm book ID.
            finish_date: Optional finish date in YYYY-MM-DD format. Defaults to today if not provided.
            start_date: Optional start date in YYYY-MM-DD format. Needed if book was never added to shelf.

        Raises:
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        logger.info(f"Marking book {book_id} as finished")

        async def _finish() -> None:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            csrf_token = self.session.get_csrf_token()
            if not csrf_token:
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

            async with self.session._session.post(
                url,
                data=data,
                headers=headers,
            ) as response:
                await self._handle_response_errors(response)
                logger.info(f"Successfully marked book {book_id} as finished")

        await retry_async(_finish, max_attempts=3)

    async def _get_readthrough_id(self, book_id: int) -> Optional[int]:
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
            
            async with self.session._session.get(url) as response:
                if response.status != 200:
                    logger.warning(f"Failed to fetch book page: {response.status}")
                    return None
                
                html = await response.text()
                
                # Look for edit_readthrough modal ID in HTML
                # Pattern: id="edit_readthrough_<readthrough_id>"
                import re
                match = re.search(r'id="edit_readthrough_(\d+)"', html)
                
                if match:
                    readthrough_id = int(match.group(1))
                    logger.debug(f"Found readthrough ID {readthrough_id} for book {book_id}")
                    return readthrough_id
                else:
                    logger.debug(f"No readthrough found for book {book_id}")
                    return None
        
        except Exception as e:
            logger.error(f"Error getting readthrough ID: {e}")
            return None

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

    def _parse_search_results(self, data: dict) -> list[BookWyrmBook]:
        """
        Parse search results from JSON response (dict format).

        Args:
            data: JSON response data.

        Returns:
            List of BookWyrmBook objects.
        """
        books = []
        results = data.get("results", [])

        for item in results:
            try:
                book = self._parse_book(item)
                books.append(book)
            except Exception as e:
                logger.warning(f"Failed to parse search result: {e}")
                continue

        return books

    def _parse_search_results_array(self, data: list) -> list[BookWyrmBook]:
        """
        Parse search results from JSON array (actual BookWyrm format).

        Args:
            data: JSON array of search results.

        Returns:
            List of BookWyrmBook objects.
        """
        books = []

        for item in data:
            try:
                # Extract book ID from key URL (e.g., "https://bookwyrm.social/book/12345")
                key = item.get("key", "")
                book_id = None
                if key:
                    parts = key.rstrip("/").split("/")
                    if parts:
                        try:
                            book_id = int(parts[-1])
                        except ValueError:
                            logger.warning(f"Could not extract book ID from key: {key}")
                            continue

                if not book_id:
                    continue

                # Create BookWyrmBook from search result
                book = BookWyrmBook(
                    id=book_id,
                    title=item.get("title", "Unknown Title"),
                    author=item.get("author", "Unknown Author"),
                    cover_url=item.get("cover"),
                    isbn=None,  # Search results don't include ISBN
                )
                books.append(book)

            except Exception as e:
                logger.warning(f"Failed to parse search result: {e}")
                continue

        return books

    def _parse_book(self, data: dict) -> BookWyrmBook:
        """
        Parse book data from JSON response.

        Args:
            data: Book data from API response.

        Returns:
            BookWyrmBook object.

        Raises:
            ValueError: If required fields missing.
        """
        # Extract author name (can be list of authors)
        authors = data.get("authors", [])
        author_name = "Unknown Author"
        if authors:
            if isinstance(authors, list) and len(authors) > 0:
                author_obj = authors[0]
                if isinstance(author_obj, dict):
                    author_name = author_obj.get("name", "Unknown Author")
                else:
                    author_name = str(author_obj)
            elif isinstance(authors, str):
                author_name = authors

        # Extract ISBN (prefer ISBN-13)
        isbn = data.get("isbn_13") or data.get("isbn_10") or data.get("isbn")

        # Extract OpenLibrary key
        openlibrary_key = data.get("openlibrary_key")

        return BookWyrmBook(
            id=data["id"],
            title=data["title"],
            author=author_name,
            cover_url=data.get("cover"),
            isbn=isbn,
            openlibrary_key=openlibrary_key,
        )

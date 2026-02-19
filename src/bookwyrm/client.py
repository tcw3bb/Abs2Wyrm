"""
BookWyrm API client.

Handles book search, shelf management, and progress updates
using BookWyrm's form-based API with session authentication.
"""

import logging
import re
from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

import aiohttp

from src.bookwyrm.exceptions import RateLimitError, SessionExpiredError
from src.bookwyrm.models import BookWyrmBook
from src.bookwyrm.session import BookWyrmSession
from src.constants import (
    BOOKWYRM_RATE_LIMIT_CAPACITY,
    BOOKWYRM_RATE_LIMIT_REFILL_RATE,
)
from src.utils.rate_limiter import RateLimiter
from src.utils.retry import retry_async

if TYPE_CHECKING:
    from src.database.models import User

logger = logging.getLogger(__name__)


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
            name="BookWyrmClient",
        )

    @classmethod
    def from_user(cls, user: "User", bookwyrm_domain: str) -> "BookWyrmClient":
        """
        Create a BookWyrmClient from a User instance.

        Args:
            user: User instance with BookWyrm credentials.
            bookwyrm_domain: Domain of the BookWyrm instance (e.g., bookwyrm.social).

        Returns:
            Configured BookWyrmClient instance with authenticated session.

        Raises:
            ValueError: If user is missing required BookWyrm credentials.
            EncryptionError: If password decryption fails.

        Example:
            >>> from src.config import get_settings
            >>> settings = get_settings()
            >>> client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)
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
                domain=bookwyrm_domain,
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

    async def search_book(
        self,
        title: str,
        author: str | None = None,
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
        query = title
        if author:
            query = f"{title} {author}"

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
                    books = self._parse_search_results_array(data)
                else:
                    # Fallback for dict format (in case API changes)
                    books = self._parse_search_results(data)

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
                    books = self._parse_search_results_array(data)
                    if books:
                        book = books[0]  # Take first result
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book
                    return None
                # Fallback for dict format
                book = self._parse_book(data)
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
                    book = self._parse_book(data)
                    logger.info(f"Found book: {book.title} (ID: {book.id})")
                    return book
                if isinstance(data, list) and data:
                    books = self._parse_search_results_array(data)
                    if books:
                        book = books[0]
                        logger.info(f"Found book: {book.title} (ID: {book.id})")
                        return book

                logger.warning(f"Empty result for OpenLibrary ID: {openlibrary_id}")
                return None

        return await retry_async(_lookup, max_attempts=3)  # type: ignore[no-any-return]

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

    async def create_book_from_metadata(
        self,
        title: str,
        author: str,
        isbn: str | None = None,
        asin: str | None = None,
    ) -> int:
        """
        Create a book via BookWyrm's /create-book form flow.

        Args:
            title: Book title.
            author: Primary author name.
            isbn: Optional ISBN (10 or 13).
            asin: Optional ASIN.

        Returns:
            Created BookWyrm book ID.

        Raises:
            ValueError: If required metadata missing or ID cannot be extracted.
            SessionExpiredError: If session expires during request.
            RateLimitError: If rate limit exceeded.
        """
        clean_title = title.strip()
        clean_author = author.strip()
        if not clean_title:
            raise ValueError("Title is required for create-book")
        if not clean_author:
            raise ValueError("Author is required for create-book")

        async def _create() -> int:
            await self.rate_limiter.acquire()
            await self.session.refresh_if_needed()

            create_url = f"{self.session.base_url}/create-book"
            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": create_url,
            }

            # Load create page to ensure fresh CSRF and form context.
            async with self.session._session.get(create_url) as get_response:  # type: ignore[union-attr]
                await self._handle_response_errors(get_response)
                create_html = await get_response.text()

            csrf_token = self.session.get_csrf_token() or self._extract_csrf_from_html(
                create_html
            )
            if csrf_token is None:
                raise SessionExpiredError("No CSRF token available for create-book")

            post_data: dict[str, str] = {
                "csrfmiddlewaretoken": csrf_token,
                "title": clean_title,
                "author": clean_author,
                "authors": clean_author,
            }

            normalized_isbn = re.sub(r"[^0-9Xx]", "", isbn or "")
            if len(normalized_isbn) == 13:
                post_data["isbn_13"] = normalized_isbn
            elif len(normalized_isbn) == 10:
                post_data["isbn_10"] = normalized_isbn
            elif normalized_isbn:
                post_data["isbn"] = normalized_isbn

            if asin and asin.strip():
                post_data["asin"] = asin.strip()

            async with self.session._session.post(  # type: ignore[union-attr]
                create_url,
                data=post_data,
                headers=headers,
                allow_redirects=False,
            ) as post_response:
                if post_response.status in (301, 302, 303, 307, 308):
                    location = post_response.headers.get("Location")
                    if location:
                        book_id = self._extract_book_id_from_location(location)
                        if book_id is not None:
                            return book_id

                        if "/create-book/confirm" in location:
                            confirm_url = self._absolute_url(location)
                            return await self._confirm_create_book(confirm_url)

                await self._handle_response_errors(post_response)
                post_html = await post_response.text()
                created_id = self._extract_book_id_from_html(post_html)
                if created_id is not None:
                    return created_id

            raise ValueError("Create-book completed but created book ID not found")

        return await retry_async(_create, max_attempts=2)  # type: ignore[no-any-return]

    async def _confirm_create_book(self, confirm_url: str) -> int:
        """Handle optional /create-book/confirm flow and return created book ID."""
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": confirm_url,
        }

        async with self.session._session.get(confirm_url) as response:  # type: ignore[union-attr]
            await self._handle_response_errors(response)
            confirm_html = await response.text()

        csrf_token = self.session.get_csrf_token() or self._extract_csrf_from_html(
            confirm_html
        )
        if csrf_token is None:
            raise SessionExpiredError("No CSRF token available for create-book confirm")

        confirm_data = {
            "csrfmiddlewaretoken": csrf_token,
            "confirm": "true",
            "confirmation": "1",
        }

        async with self.session._session.post(  # type: ignore[union-attr]
            confirm_url,
            data=confirm_data,
            headers=headers,
            allow_redirects=False,
        ) as response:
            if response.status in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                book_id = self._extract_book_id_from_location(location)
                if book_id is not None:
                    return book_id

            await self._handle_response_errors(response)
            html = await response.text()
            book_id = self._extract_book_id_from_html(html)
            if book_id is not None:
                return book_id

        raise ValueError("Create-book confirm completed but created book ID not found")

    def _extract_csrf_from_html(self, html: str) -> str | None:
        """Extract CSRF token from generic Django form HTML."""
        match = re.search(
            r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)["\']',
            html,
            flags=re.IGNORECASE,
        )
        if match:
            return match.group(1)
        return None

    def _extract_book_id_from_location(self, location: str | None) -> int | None:
        """Extract `/book/<id>` from redirect location."""
        if not location:
            return None
        match = re.search(r"/book/(\d+)", location)
        if match:
            return int(match.group(1))
        return None

    def _extract_book_id_from_html(self, html: str) -> int | None:
        """Extract a created book ID from HTML response body."""
        match = re.search(r"/book/(\d+)", html)
        if match:
            return int(match.group(1))
        return None

    def _absolute_url(self, location: str) -> str:
        """Convert a redirect location to an absolute URL."""
        absolute = urljoin(f"{self.session.base_url}/", location)
        parsed_target = urlparse(absolute)
        parsed_base = urlparse(self.session.base_url)

        if parsed_target.scheme not in {"http", "https"}:
            raise ValueError("Invalid redirect scheme in create-book flow")

        if parsed_target.hostname != parsed_base.hostname:
            raise ValueError("Unsafe redirect host in create-book flow")

        return absolute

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
                import re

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

    def _extract_book_id(self, data: dict) -> int | None:
        """
        Extract book ID from various data formats.

        Args:
            data: Book data from API response.

        Returns:
            Book ID if found, None otherwise.
        """
        # Try direct ID field first
        if "id" in data:
            return data["id"]  # type: ignore[no-any-return]

        # Try extracting from key URL (e.g., "https://bookwyrm.social/book/12345")
        key = data.get("key", "")
        if key:
            parts = key.rstrip("/").split("/")
            if parts:
                try:
                    return int(parts[-1])
                except ValueError:
                    logger.warning(f"Could not extract book ID from key: {key}")

        return None

    def _extract_authors(self, data: dict) -> str:
        """
        Extract primary author name from various data formats.

        Args:
            data: Book data from API response.

        Returns:
            Primary author name, or "Unknown Author" if not found.
        """
        # Check for authors field (can be list, dict, or string)
        authors = data.get("authors", [])
        if authors:
            if isinstance(authors, list) and len(authors) > 0:
                author_obj = authors[0]
                if isinstance(author_obj, dict):
                    return author_obj.get("name", "Unknown Author")  # type: ignore[no-any-return]
                return str(author_obj)
            if isinstance(authors, str):
                return authors

        # Check for author field (simple string format from array results)
        author = data.get("author")
        if author:
            return author  # type: ignore[no-any-return]

        return "Unknown Author"

    def _extract_isbn(self, data: dict) -> str | None:
        """
        Extract ISBN from book data (prefers ISBN-13 over ISBN-10).

        Args:
            data: Book data from API response.

        Returns:
            ISBN if found, None otherwise.
        """
        return data.get("isbn_13") or data.get("isbn_10") or data.get("isbn")

    def _extract_cover_url(self, data: dict) -> str | None:
        """
        Extract cover image URL from book data.

        Args:
            data: Book data from API response.

        Returns:
            Cover URL if found, None otherwise.
        """
        return data.get("cover") or data.get("cover_url")

    def _parse_book_data(
        self, data: dict, source: str = "details"
    ) -> BookWyrmBook | None:
        """
        Parse BookWyrm book data into standardized format.

        Handles multiple data formats from different API endpoints:
        - Search results (array format with "key" URL)
        - Search results (dict format with "results" array)
        - Book details (full book object)
        - ISBN lookup results

        Args:
            data: Raw book data from BookWyrm API.
            source: Source type ("search", "details", "isbn") for logging context.

        Returns:
            BookWyrmBook object if parsing successful, None otherwise.
        """
        try:
            # Extract book ID (required field)
            book_id = self._extract_book_id(data)
            if book_id is None:
                logger.warning(f"No book ID found in {source} data")
                return None

            # Extract required fields
            title = data.get("title", "Unknown Title")
            author = self._extract_authors(data)

            # Extract optional fields
            isbn = self._extract_isbn(data)
            cover_url = self._extract_cover_url(data)
            openlibrary_key = data.get("openlibrary_key")

            return BookWyrmBook(
                id=book_id,
                title=title,
                author=author,
                cover_url=cover_url,
                isbn=isbn,
                openlibrary_key=openlibrary_key,
            )

        except Exception as e:
            logger.warning(f"Failed to parse book from {source}: {e}")
            return None

    def _parse_search_results(self, data: dict) -> list[BookWyrmBook]:
        """
        Parse search results from JSON response (dict format).

        Args:
            data: JSON response data with "results" key.

        Returns:
            List of BookWyrmBook objects.
        """
        books = []
        results = data.get("results", [])

        for item in results:
            book = self._parse_book_data(item, source="search")
            if book:
                books.append(book)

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
            book = self._parse_book_data(item, source="search")
            if book:
                books.append(book)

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
        book = self._parse_book_data(data, source="details")
        if book is None:
            raise ValueError("Failed to parse book data: missing required fields")
        return book

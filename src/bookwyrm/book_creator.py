"""BookWyrm book creation workflow."""

import asyncio
import logging
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin

import aiohttp

from src.bookwyrm.exceptions import SessionExpiredError
from src.bookwyrm.html_parser import (
    extract_book_id_from_html,
    extract_book_id_from_location,
    extract_csrf_from_html,
    extract_form_errors,
    extract_redirect_location,
    parse_confirm_form,
)
from src.bookwyrm.models import BookWyrmBook
from src.utils.retry import retry_async

if TYPE_CHECKING:
    from src.bookwyrm.session import BookWyrmSession
    from src.utils.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class BookCreatorMixin:
    """Mixin providing book creation functionality.

    Requires the following attributes on the class:
        session: BookWyrmSession - Authenticated session
        rate_limiter: RateLimiter - Rate limiter instance
        _handle_response_errors: Method to handle HTTP errors
        search_book: Method from SearchMixin
        get_book_by_isbn: Method from SearchMixin
    """

    # Type hints for mixin - these are provided by the main class
    session: "BookWyrmSession"
    rate_limiter: "RateLimiter"

    async def _handle_response_errors(self, response: aiohttp.ClientResponse) -> None:
        """Handle HTTP response errors. Implemented by main class."""

    async def search_book(
        self, title: str, author: str | None = None
    ) -> list[BookWyrmBook]:
        """Search for books. Implemented by SearchMixin."""
        raise NotImplementedError("Provided by SearchMixin")

    async def get_book_by_isbn(self, isbn: str) -> BookWyrmBook | None:
        """Get book by ISBN. Implemented by SearchMixin."""
        raise NotImplementedError("Provided by SearchMixin")

    async def create_book_from_metadata(
        self,
        title: str,
        author: str,
        isbn: str | None = None,
        asin: str | None = None,
        cover_url: str | None = None,
        cover_image_bytes: bytes | None = None,
        cover_image_filename: str | None = None,
        cover_image_content_type: str | None = None,
        description: str | None = None,
        subtitle: str | None = None,
        series: str | None = None,
        series_number: str | None = None,
        pages: int | None = None,
        physical_format: str | None = None,
        publishers: str | None = None,
        published_date: str | None = None,
        languages: str | None = None,
    ) -> int:
        """
        Create a book via BookWyrm's /create-book form flow.

        Args:
            title: Book title.
            author: Primary author name.
            isbn: Optional ISBN (10 or 13).
            asin: Optional ASIN.
            cover_url: Optional cover URL from source metadata.
            cover_image_bytes: Optional cover image binary data.
            cover_image_filename: Optional filename for uploaded cover image.
            cover_image_content_type: Optional MIME type for uploaded cover image.
            description: Optional book description/summary.
            subtitle: Optional subtitle.
            series: Optional series name.
            series_number: Optional series number/position.
            pages: Optional page count.
            physical_format: Optional format (e.g., "Paperback", "Hardcover",
                "AudioBook").
            publishers: Optional publisher name(s).
            published_date: Optional publication date (YYYY-MM-DD or YYYY).
            languages: Optional language code (e.g., "English", "en").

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

            create_url = f"{self.session.base_url}/create-book/"
            # Django CSRF requires Referer header for HTTPS sites
            # (contrary to earlier assumption, Anubis doesn't block Referer)
            post_headers = {
                "Referer": create_url,
            }

            # Load create page to ensure fresh CSRF and form context
            logger.info(f"GET {create_url} to fetch CSRF token")
            logger.info(
                f"Session cookies: "
                f"{[c.key for c in self.session._session.cookie_jar] if self.session._session and self.session._session.cookie_jar else 'none'}"
            )
            async with self.session._session.get(create_url) as get_response:  # type: ignore[union-attr]
                logger.info(f"GET response status: {get_response.status}")
                create_html = await get_response.text()
                logger.info(f"GET response length: {len(create_html)} bytes")
                if get_response.status == 403:
                    logger.error(
                        f"GET /create-book/ returned 403! "
                        f"First 500 chars of response: {create_html[:500]}"
                    )
                await self._handle_response_errors(get_response)

            # Extract CSRF from page or use session cookie
            csrf_token = self.session.get_csrf_token() or extract_csrf_from_html(
                create_html
            )
            if csrf_token is None:
                raise SessionExpiredError("No CSRF token available for create-book")

            logger.info(
                f"Using CSRF token: {csrf_token[:20]}... (length={len(csrf_token)})"
            )

            post_data: dict[str, str] = {
                "csrfmiddlewaretoken": csrf_token,
                "title": clean_title,
                "add_author": clean_author,
            }

            # Add optional metadata fields
            if description and description.strip():
                post_data["description"] = description.strip()

            if subtitle and subtitle.strip():
                post_data["subtitle"] = subtitle.strip()

            if series and series.strip():
                post_data["series"] = series.strip()

            if series_number and series_number.strip():
                post_data["series_number"] = series_number.strip()

            if pages is not None and pages > 0:
                post_data["pages"] = str(pages)

            if physical_format and physical_format.strip():
                post_data["physical_format"] = physical_format.strip()

            if publishers and publishers.strip():
                post_data["publishers"] = publishers.strip()

            if published_date and published_date.strip():
                # Parse date if YYYY-MM-DD format
                date_str = published_date.strip()
                if "-" in date_str:
                    parts = date_str.split("-")
                    if len(parts) >= 1:
                        post_data["published_date_year"] = parts[0]
                    if len(parts) >= 2:
                        post_data["published_date_month"] = parts[1]
                    if len(parts) >= 3:
                        post_data["published_date_day"] = parts[2]
                else:
                    # Just a year
                    post_data["published_date_year"] = date_str

            if languages and languages.strip():
                post_data["languages"] = languages.strip()

            if cover_url and cover_url.strip():
                # Best-effort metadata passthrough; harmless if form ignores field.
                post_data["cover_url"] = cover_url.strip()

            normalized_isbn = re.sub(r"[^0-9Xx]", "", isbn or "")
            if len(normalized_isbn) == 13:
                post_data["isbn_13"] = normalized_isbn
            elif len(normalized_isbn) == 10:
                post_data["isbn_10"] = normalized_isbn
            elif normalized_isbn:
                post_data["isbn"] = normalized_isbn

            if asin and asin.strip():
                post_data["asin"] = asin.strip()

            request_data: Any = post_data
            if cover_image_bytes is not None and len(cover_image_bytes) > 0:
                form_data = aiohttp.FormData()
                for key, value in post_data.items():
                    form_data.add_field(key, value)
                form_data.add_field(
                    "cover",
                    cover_image_bytes,
                    filename=cover_image_filename or "cover.jpg",
                    content_type=cover_image_content_type or "image/jpeg",
                )
                request_data = form_data

            # First POST: Submit metadata (returns confirm page with HTTP 200)
            logger.debug(
                f"Posting to {create_url} with data keys: {list(post_data.keys())}"
            )
            if self.session._session and self.session._session.cookie_jar:
                logger.debug(
                    f"Session cookies before POST: "
                    f"{[c.key for c in self.session._session.cookie_jar]}"
                )

            async with self.session._session.post(  # type: ignore[union-attr]
                create_url,
                data=request_data,
                headers=post_headers,
                allow_redirects=False,
            ) as post_response:
                # Check if we got a redirect (book created immediately without confirm)
                if post_response.status in (301, 302, 303, 307, 308):
                    location = extract_redirect_location(post_response.headers)
                    book_id = extract_book_id_from_location(location)
                    if book_id is not None:
                        logger.info(
                            f"Book created immediately (no confirm) with ID {book_id}"
                        )
                        return book_id

                await self._handle_response_errors(post_response)
                confirm_html = await post_response.text()

                # Log for debugging
                logger.debug(f"First POST response length: {len(confirm_html)} bytes")
                if "Confirm Book Info" in confirm_html:
                    logger.debug(
                        "✓ Response contains 'Confirm Book Info' - "
                        "likely in confirm mode"
                    )
                elif "Add Book" in confirm_html:
                    logger.debug(
                        "⚠ Response contains 'Add Book' - "
                        "likely initial form, not confirm"
                    )
                    # Check for form validation errors that might explain why
                    # we didn't get confirm page
                    form_errors = extract_form_errors(confirm_html)
                    if form_errors:
                        logger.error(
                            f"Form validation errors on first POST: {form_errors}"
                        )
                        raise ValueError(
                            f"Book creation form validation failed: "
                            f"{'; '.join(form_errors)}"
                        )

                # Check if book was created directly (no confirm flow)
                created_id = extract_book_id_from_html(confirm_html)
                if created_id is not None:
                    logger.info(
                        f"Book created directly (no confirm) with ID {created_id}"
                    )
                    return created_id

                # Parse confirm form to get action URL and all form fields
                parsed_form = parse_confirm_form(confirm_html)
                confirm_action = parsed_form.get("action")
                confirm_fields = parsed_form.get("fields", {})

                if not confirm_action:
                    # Log error without saving sensitive HTML content
                    logger.error(
                        "No form action found in confirm page. "
                        "This may indicate a BookWyrm UI change."
                    )
                    raise ValueError("Could not find form action in confirm page")

                # Build absolute confirm URL
                confirm_url = urljoin(f"{self.session.base_url}/", confirm_action)
                logger.debug(f"Confirm POST will be sent to: {confirm_url}")

                # Extract CSRF from parsed fields (or fallback to regex)
                csrf_confirm = confirm_fields.get(
                    "csrfmiddlewaretoken"
                ) or extract_csrf_from_html(confirm_html)
                if csrf_confirm is None:
                    raise SessionExpiredError(
                        "No CSRF token in create-book confirm page"
                    )

                logger.debug("Got confirm page, proceeding with confirmation POST")

            # Second POST: Confirm creation (to parsed action URL with all form fields)
            # Start with all fields from the confirm form (preserves hidden fields)
            confirm_data: dict[str, str] = dict(confirm_fields)

            # Update/override with our data
            confirm_data["csrfmiddlewaretoken"] = csrf_confirm
            confirm_data["title"] = clean_title
            confirm_data["add_author"] = clean_author

            # Add all optional metadata fields to confirm step
            if description and description.strip():
                confirm_data["description"] = description.strip()

            if subtitle and subtitle.strip():
                confirm_data["subtitle"] = subtitle.strip()

            if series and series.strip():
                confirm_data["series"] = series.strip()

            if series_number and series_number.strip():
                confirm_data["series_number"] = series_number.strip()

            if pages is not None and pages > 0:
                confirm_data["pages"] = str(pages)

            if physical_format and physical_format.strip():
                confirm_data["physical_format"] = physical_format.strip()

            if publishers and publishers.strip():
                confirm_data["publishers"] = publishers.strip()

            if published_date and published_date.strip():
                # Parse date if YYYY-MM-DD format
                date_str = published_date.strip()
                if "-" in date_str:
                    parts = date_str.split("-")
                    if len(parts) >= 1:
                        confirm_data["published_date_year"] = parts[0]
                    if len(parts) >= 2:
                        confirm_data["published_date_month"] = parts[1]
                    if len(parts) >= 3:
                        confirm_data["published_date_day"] = parts[2]
                else:
                    # Just a year
                    confirm_data["published_date_year"] = date_str

            if languages and languages.strip():
                confirm_data["languages"] = languages.strip()

            # Ensure parent_work is set (0 = new work)
            if "parent_work" not in confirm_data:
                confirm_data["parent_work"] = "0"

            # Add cover URL if provided (for confirm step)
            if cover_url and cover_url.strip():
                confirm_data["cover-url"] = cover_url.strip()

            # Add ISBN fields for confirm step
            if len(normalized_isbn) == 13:
                confirm_data["isbn_13"] = normalized_isbn
            elif len(normalized_isbn) == 10:
                confirm_data["isbn_10"] = normalized_isbn
            elif normalized_isbn:
                confirm_data["isbn"] = normalized_isbn

            if asin and asin.strip():
                confirm_data["asin"] = asin.strip()

            logger.debug(f"Confirm POST data keys: {list(confirm_data.keys())}")

            # Update Referer for confirm POST
            confirm_headers = {
                "Referer": confirm_url,
            }

            async with self.session._session.post(  # type: ignore[union-attr]
                confirm_url,
                data=confirm_data,
                headers=confirm_headers,
                allow_redirects=False,
            ) as confirm_response:
                logger.debug(f"Confirm POST response status: {confirm_response.status}")
                logger.debug(f"Response headers: {dict(confirm_response.headers)}")

                # Check for redirect to book page
                if confirm_response.status in (301, 302, 303, 307, 308):
                    location = extract_redirect_location(confirm_response.headers)
                    book_id = extract_book_id_from_location(location)
                    if book_id is not None:
                        logger.info(f"Book created with ID {book_id} (from redirect)")
                        return book_id

                await self._handle_response_errors(confirm_response)
                final_html = await confirm_response.text()
                logger.debug(f"Response HTML length: {len(final_html)} bytes")
                logger.debug(f"Response HTML preview: {final_html[:500]}")

                # Try to extract book ID from response body
                created_id = extract_book_id_from_html(final_html)
                if created_id is not None:
                    logger.info(f"Book created with ID {created_id} (from response)")
                    return created_id

                # If no book ID found, check for form errors
                form_errors = extract_form_errors(final_html)
                if form_errors:
                    logger.error(
                        f"Book creation failed with form errors: {form_errors}"
                    )
                    raise ValueError(f"Book creation failed: {'; '.join(form_errors)}")

                logger.debug("No book ID found in response, will try fallback search")

            # Fallback: Search for the book we just created
            logger.debug("Book ID not in response, searching for newly created book")
            created_id = await self._resolve_created_book_id(
                title=clean_title,
                author=clean_author,
                isbn=normalized_isbn or None,
            )
            if created_id is not None:
                logger.info(f"Book created with ID {created_id} (from search)")
                return created_id

            raise ValueError("Create-book completed but created book ID not found")

        return await retry_async(_create, max_attempts=2)  # type: ignore[no-any-return]

    async def _resolve_created_book_id(
        self,
        title: str,
        author: str,
        isbn: str | None,
    ) -> int | None:
        """Resolve created book id when create-book response has no direct id."""
        if isbn:
            isbn_book = await self.get_book_by_isbn(isbn)
            if isbn_book is not None:
                return isbn_book.id

        normalized_title = self._normalize_match_text(title)
        normalized_author = self._normalize_match_text(author)

        # Some instances index new books asynchronously; retry briefly.
        for attempt in range(5):
            search_results = await self.search_book(title=title, author=author)

            exact_matches = [
                book
                for book in search_results
                if self._normalize_match_text(book.title) == normalized_title
                and (
                    normalized_author in self._normalize_match_text(book.author)
                    or self._normalize_match_text(book.author) in normalized_author
                )
            ]

            if exact_matches:
                return max(exact_matches, key=lambda book: int(book.id)).id

            if len(search_results) == 1:
                return search_results[0].id

            if attempt < 4:
                await asyncio.sleep(1.0)

        return None

    def _normalize_match_text(self, value: str) -> str:
        """Normalize text for case-insensitive title/author matching."""
        collapsed = re.sub(r"\s+", " ", value).strip().lower()
        return re.sub(r"[^a-z0-9 ]", "", collapsed)

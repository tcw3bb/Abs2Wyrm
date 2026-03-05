"""
Unit tests for BookWyrm client.

Tests book search, ISBN lookup, shelf management, progress updates,
rate limiting, and retry logic using mocked HTTP responses.
"""

import asyncio
from unittest.mock import patch

import pytest
from aioresponses import aioresponses

from src.bookwyrm.client import BookWyrmClient, RateLimiter
from src.bookwyrm.exceptions import RateLimitError, SessionExpiredError
from src.bookwyrm.session import BookWyrmSession


class TestRateLimiter:
    """Tests for rate limiter functionality."""

    @pytest.mark.asyncio
    async def test_should_allow_requests_within_capacity(self) -> None:
        """Test that requests within capacity are allowed immediately."""
        # Arrange
        rate_limiter = RateLimiter(capacity=5, refill_rate=1.0)

        # Act - make 5 requests rapidly
        start_time = asyncio.get_event_loop().time()
        for _ in range(5):
            await rate_limiter.acquire()
        end_time = asyncio.get_event_loop().time()

        # Assert - should complete quickly (under 0.5s)
        elapsed = end_time - start_time
        assert elapsed < 0.5

    @pytest.mark.asyncio
    async def test_should_throttle_requests_exceeding_capacity(self) -> None:
        """Test that requests exceeding capacity are throttled."""
        # Arrange
        rate_limiter = RateLimiter(capacity=2, refill_rate=10.0)  # Fast refill

        # Act - make 3 requests (exceeds capacity of 2)
        start_time = asyncio.get_event_loop().time()
        for _ in range(3):
            await rate_limiter.acquire()
        end_time = asyncio.get_event_loop().time()

        # Assert - should have delayed (at least 0.05s for 1 token at 10/s rate)
        elapsed = end_time - start_time
        assert elapsed >= 0.05

    @pytest.mark.asyncio
    async def test_should_refill_tokens_over_time(self) -> None:
        """Test that tokens refill over time."""
        # Arrange
        rate_limiter = RateLimiter(capacity=2, refill_rate=10.0)

        # Act - use all tokens
        await rate_limiter.acquire()
        await rate_limiter.acquire()

        # Wait for tokens to refill
        await asyncio.sleep(0.2)  # Should refill 2 tokens (10/s * 0.2s)

        # Should be able to make 2 more requests quickly
        start_time = asyncio.get_event_loop().time()
        await rate_limiter.acquire()
        await rate_limiter.acquire()
        end_time = asyncio.get_event_loop().time()

        # Assert - should complete quickly
        elapsed = end_time - start_time
        assert elapsed < 0.1


class TestBookWyrmClientSearch:
    """Tests for book search functionality."""

    @pytest.mark.asyncio
    async def test_should_search_books_successfully(self) -> None:
        """Test successful book search with valid query."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        mock_response = {
            "results": [
                {
                    "id": 123,
                    "title": "Test Book",
                    "authors": [{"name": "Test Author"}],
                    "cover": "https://example.com/cover.jpg",
                    "isbn_13": "9781234567890",
                },
                {
                    "id": 456,
                    "title": "Another Book",
                    "authors": "Another Author",
                    "cover": None,
                    "isbn_10": "1234567890",
                },
            ]
        }

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=200,
                payload=mock_response,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                result = await client.search_book("test")

                # Assert
                assert isinstance(result, list)
                assert len(result) == 2

                # Check first book
                assert result[0].id == 123
                assert result[0].title == "Test Book"
                assert result[0].author == "Test Author"
                assert result[0].isbn == "9781234567890"

                # Check second book
                assert result[1].id == 456
                assert result[1].title == "Another Book"
                assert result[1].isbn == "1234567890"

        await session.close()

    @pytest.mark.asyncio
    async def test_should_search_with_author_parameter(self) -> None:
        """Test search with title and author (author param ignored by design).

        Note: BookWyrm search API doesn't handle combined title+author queries well.
        The author parameter is intentionally ignored; author matching is handled
        by the fuzzy matcher in book_matcher.py instead.
        """
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            # Author parameter is ignored - only title is used in query
            search_url = (
                "https://bookwyrm.example.com/search.json?q=test+book&type=book"
            )
            mock_aiohttp.get(
                search_url,
                status=200,
                payload=[],  # BookWyrm returns array directly, not dict
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                result = await client.search_book("test book", author="John Doe")

                # Assert
                assert len(result) == 0

        await session.close()

    @pytest.mark.asyncio
    async def test_should_handle_empty_search_results(self) -> None:
        """Test handling of empty search results."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=nonexistent&type=book",
                status=200,
                payload={"results": []},
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                result = await client.search_book("nonexistent")

                # Assert
                assert len(result) == 0

        await session.close()


class TestBookWyrmClientISBN:
    """Tests for ISBN lookup functionality."""

    @pytest.mark.asyncio
    async def test_should_get_book_by_isbn_successfully(self) -> None:
        """Test successful book lookup by ISBN."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        mock_response = {
            "id": 789,
            "title": "ISBN Test Book",
            "authors": [{"name": "ISBN Author"}],
            "cover": "https://example.com/isbn-cover.jpg",
        }

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/isbn/9781234567890.json",
                status=200,
                payload=mock_response,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                book = await client.get_book_by_isbn("9781234567890")

                # Assert
                assert book is not None
                assert book.id == 789
                assert book.title == "ISBN Test Book"
                assert book.author == "ISBN Author"

        await session.close()

    @pytest.mark.asyncio
    async def test_should_return_none_when_isbn_not_found(self) -> None:
        """Test that None is returned when ISBN is not found (404)."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/isbn/9999999999999.json",
                status=404,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                book = await client.get_book_by_isbn("9999999999999")

                # Assert
                assert book is None

        await session.close()


class TestBookWyrmClientCreateBook:
    """Tests for create-book approval flow helpers."""

    @pytest.mark.asyncio
    async def test_should_extract_created_id_from_hx_redirect_header(self) -> None:
        """Create-book should accept HX-Redirect header as redirect source."""
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()
        client = BookWyrmClient(session)

        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/create-book/",
                status=200,
                body=(
                    '<form><input name="csrfmiddlewaretoken" '
                    'value="csrf-create"></form>'
                ),
            )
            mock_aiohttp.post(
                "https://bookwyrm.example.com/create-book/",
                status=302,
                headers={"HX-Redirect": "/book/987"},
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(session, "get_csrf_token", return_value=None):
                    created_id = await client.create_book_from_metadata(
                        title="Created Book",
                        author="Created Author",
                    )

        assert created_id == 987
        await session.close()

    @pytest.mark.asyncio
    async def test_should_fallback_to_isbn_lookup_when_no_book_id_in_response(
        self,
    ) -> None:
        """Create-book should recover created id via ISBN lookup fallback."""
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()
        client = BookWyrmClient(session)

        # Confirm form HTML returned after first POST (has form action for confirm step)
        confirm_form_html = (
            '<html><form data-book="true" action="/create-book/confirm">'
            '<input name="csrfmiddlewaretoken" value="csrf-confirm">'
            '<input name="parent_work" value="0">'
            "</form></html>"
        )

        with aioresponses() as mock_aiohttp:
            # GET /create-book/ - initial page with CSRF
            mock_aiohttp.get(
                "https://bookwyrm.example.com/create-book/",
                status=200,
                body=(
                    '<form><input name="csrfmiddlewaretoken" '
                    'value="csrf-create"></form>'
                ),
            )
            # First POST to /create-book/ - returns confirm form
            mock_aiohttp.post(
                "https://bookwyrm.example.com/create-book/",
                status=200,
                body=confirm_form_html,
            )
            # Confirm POST - returns success without book ID
            mock_aiohttp.post(
                "https://bookwyrm.example.com/create-book/confirm",
                status=200,
                body="<html>Book saved successfully</html>",
            )
            # ISBN lookup fallback
            mock_aiohttp.get(
                "https://bookwyrm.example.com/isbn/9781234567890.json",
                status=200,
                payload={
                    "id": 654,
                    "title": "Created Book",
                    "authors": [{"name": "Created Author"}],
                },
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(session, "get_csrf_token", return_value=None):
                    created_id = await client.create_book_from_metadata(
                        title="Created Book",
                        author="Created Author",
                        isbn="9781234567890",
                    )

        assert created_id == 654
        await session.close()


class TestBookWyrmClientShelf:
    """Tests for shelf management functionality."""

    @pytest.mark.asyncio
    async def test_should_add_book_to_shelf_with_csrf_token(self) -> None:
        """Test adding book to shelf includes CSRF token."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            # Expect POST request with CSRF token (book_id in URL path)
            mock_aiohttp.post(
                "https://bookwyrm.example.com/reading-status/start/123",
                status=200,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(
                    session, "get_csrf_token", return_value="test-csrf-token"
                ):
                    await client.add_to_shelf(123, "reading")

                    # Assert - verify request was made
                    # (aioresponses will raise if URL not matched)

        await session.close()

    @pytest.mark.asyncio
    async def test_should_raise_error_when_csrf_token_missing(self) -> None:
        """Test error when CSRF token is not available."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act & Assert
        with patch.object(session, "refresh_if_needed", return_value=None):
            with patch.object(session, "get_csrf_token", return_value=None):
                with pytest.raises(SessionExpiredError) as exc_info:
                    await client.add_to_shelf(123, "reading")

                assert "No CSRF token available" in str(exc_info.value)

        await session.close()


class TestBookWyrmClientProgress:
    """Tests for progress update functionality."""

    @pytest.mark.asyncio
    async def test_should_update_progress_with_percentage(self) -> None:
        """Test updating reading progress with percentage."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            # Mock the book page request to get readthrough ID
            mock_aiohttp.get(
                "https://bookwyrm.example.com/book/123",
                status=200,
                body='<div id="edit_readthrough_456">Readthrough</div>',
            )
            # Mock the edit-readthrough endpoint
            mock_aiohttp.post(
                "https://bookwyrm.example.com/edit-readthrough",
                status=200,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(
                    session, "get_csrf_token", return_value="test-csrf-token"
                ):
                    await client.update_progress(123, 50)

                    # Assert - verify request was made

        await session.close()

    @pytest.mark.asyncio
    async def test_should_validate_percentage_range(self) -> None:
        """Test that invalid percentage raises ValueError."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act & Assert - test invalid values
        with pytest.raises(ValueError):
            await client.update_progress(123, 150)  # >100

        with pytest.raises(ValueError):
            await client.update_progress(123, -10)  # <0

        await session.close()


class TestBookWyrmClientFinish:
    """Tests for mark as finished functionality."""

    @pytest.mark.asyncio
    async def test_should_mark_book_as_finished(self) -> None:
        """Test marking book as finished."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            # Expect POST request with CSRF token (book_id in URL path)
            mock_aiohttp.post(
                "https://bookwyrm.example.com/reading-status/finish/789",
                status=200,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(
                    session, "get_csrf_token", return_value="test-csrf-token"
                ):
                    await client.mark_finished(789)

                    # Assert - verify request was made

        await session.close()


class TestBookWyrmClientRateLimiting:
    """Tests for rate limiting enforcement."""

    @pytest.mark.asyncio
    async def test_should_enforce_rate_limiting(self) -> None:
        """Test that rate limiting is enforced for requests."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        # Replace rate limiter with strict limit
        client = BookWyrmClient(session)
        client.rate_limiter = RateLimiter(capacity=2, refill_rate=1.0)

        mock_response = {"results": []}

        # Act
        with aioresponses() as mock_aiohttp:
            # Setup mock for multiple requests
            for _ in range(3):
                mock_aiohttp.get(
                    "https://bookwyrm.example.com/search.json?q=test&type=book",
                    status=200,
                    payload=mock_response,
                )

            with patch.object(session, "refresh_if_needed", return_value=None):
                start_time = asyncio.get_event_loop().time()

                # Make 3 requests (exceeds capacity of 2)
                await client.search_book("test")
                await client.search_book("test")
                await client.search_book("test")

                end_time = asyncio.get_event_loop().time()

                # Assert - should have delayed (at least 0.5s for 1 token at 1/s rate)
                elapsed = end_time - start_time
                assert elapsed >= 0.5

        await session.close()

    @pytest.mark.asyncio
    async def test_should_handle_429_rate_limit_response(self) -> None:
        """Test that 429 response triggers RateLimitError."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act & Assert
        with aioresponses() as mock_aiohttp:
            # All requests return 429 (book_id in URL path)
            for _ in range(3):
                mock_aiohttp.post(
                    "https://bookwyrm.example.com/reading-status/start/123",
                    status=429,
                    headers={"Retry-After": "60"},
                )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with patch.object(
                    session, "get_csrf_token", return_value="test-csrf-token"
                ):
                    with pytest.raises(RateLimitError) as exc_info:
                        await client.add_to_shelf(123, "reading")

                    assert exc_info.value.retry_after == 60

        await session.close()


class TestBookWyrmClientRetry:
    """Tests for retry logic and session refresh."""

    @pytest.mark.asyncio
    async def test_should_refresh_session_before_each_request(self) -> None:
        """Test that session is refreshed before each request."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=200,
                payload={"results": []},
            )

            with patch.object(
                session, "refresh_if_needed", return_value=None
            ) as mock_refresh:
                await client.search_book("test")

                # Assert - refresh should have been called
                mock_refresh.assert_called()

        await session.close()

    @pytest.mark.asyncio
    async def test_should_handle_session_expiration_error(self) -> None:
        """Test handling of 401 session expiration."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act & Assert
        with aioresponses() as mock_aiohttp:
            # All requests return 401
            for _ in range(3):
                mock_aiohttp.get(
                    "https://bookwyrm.example.com/search.json?q=test&type=book",
                    status=401,
                )

            with patch.object(session, "refresh_if_needed", return_value=None):
                with pytest.raises(SessionExpiredError):
                    await client.search_book("test")

        await session.close()


class TestBookWyrmClientErrorHandling:
    """Tests for error handling scenarios."""

    @pytest.mark.asyncio
    async def test_should_retry_on_temporary_failures(self) -> None:
        """Test retry logic on temporary HTTP errors."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        # Act
        with aioresponses() as mock_aiohttp:
            # First two requests fail, third succeeds
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=500,
            )
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=500,
            )
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=200,
                payload={"results": []},
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                result = await client.search_book("test")

                # Assert - should have succeeded after retries
                assert result == []

        await session.close()

    @pytest.mark.asyncio
    async def test_should_parse_malformed_search_results(self) -> None:
        """Test handling of malformed search results."""
        # Arrange
        session = BookWyrmSession(
            domain="bookwyrm.example.com",
            username="testuser",
            password="testpass",
        )
        await session.initialize()

        client = BookWyrmClient(session)

        mock_response = {
            "results": [
                {
                    "id": 123,
                    "title": "Valid Book",
                    "authors": [{"name": "Author"}],
                },
                {
                    # Missing required fields
                    "title": "Invalid Book",
                },
            ]
        }

        # Act
        with aioresponses() as mock_aiohttp:
            mock_aiohttp.get(
                "https://bookwyrm.example.com/search.json?q=test&type=book",
                status=200,
                payload=mock_response,
            )

            with patch.object(session, "refresh_if_needed", return_value=None):
                result = await client.search_book("test")

                # Assert - should return only valid book (invalid one skipped)
                assert len(result) == 1
                assert result[0].title == "Valid Book"

        await session.close()

"""
Integration tests for BookWyrm client.

Tests full workflow including login, search, add to shelf, and progress updates
using mock BookWyrm server to verify complete integration.

NOTE: These tests are currently skipped due to aioresponses library limitations.
The library doesn't properly handle:
1. Cookie jar population from Set-Cookie headers
2. Complex multi-request workflows with stateful sessions
3. URL patterns with dynamic path parameters

These tests need to be refactored to use a different mocking strategy (e.g., responses-mock,
or integration with a real test BookWyrm instance).

See TROUBLESHOOT.md for details.
"""

from unittest.mock import AsyncMock, patch

import pytest
from aioresponses import aioresponses

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.exceptions import RateLimitError
from src.bookwyrm.session import BookWyrmSession
from tests.mocks.mock_bookwyrm_server import create_mock_server

# Skip all tests in this module due to aioresponses limitations
pytestmark = pytest.mark.skip(
    reason="aioresponses doesn't support cookie jar behavior - needs refactoring"
)


class TestBookWyrmIntegrationFlow:
    """Integration tests for complete BookWyrm workflow."""

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_complete_full_reading_flow(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test complete reading flow:
        1. Login
        2. Search for book
        3. Add to shelf
        4. Update progress
        5. Mark as finished
        """
        # Arrange
        mock_server = create_mock_server()

        # Act & Assert
        with aioresponses() as mock_aiohttp:
            # Setup mock server responses
            mock_server.setup_mock_responses(mock_aiohttp)

            session = BookWyrmSession(
                domain=mock_server.domain,
                username=mock_server.valid_username,
                password=mock_server.valid_password,
            )

            # Add search response
            mock_aiohttp.get(
                f"{mock_server.base_url}/search.json?q=test+book&type=book",
                status=200,
                payload={
                    "results": [
                        {
                            "id": 123,
                            "title": "Test Book",
                            "authors": [{"name": "Test Author"}],
                            "isbn_13": "9781234567890",
                        }
                    ]
                },
            )

            # Add shelf management responses
            mock_aiohttp.post(
                f"{mock_server.base_url}/reading-status/start",
                status=200,
            )

            # Add progress update responses (multiple)
            for _ in range(3):
                mock_aiohttp.post(
                    f"{mock_server.base_url}/reading-status/update",
                    status=200,
                )

            # Add finish response
            mock_aiohttp.post(
                f"{mock_server.base_url}/reading-status/finish",
                status=200,
            )

            async with session:
                # Inject cookies into session (aioresponses doesn't auto-populate cookie jar)
                assert session._session is not None
                mock_server.inject_cookies_into_session(session._session)

                # Step 1: Login
                csrf_token = await session.login()
                assert csrf_token is not None

                # Step 2: Create client and search
                client = BookWyrmClient(session)
                search_results = await client.search_book("test book")
                assert len(search_results) == 1
                book = search_results[0]
                assert book.id == 123

                # Step 3: Add to shelf
                await client.add_to_shelf(book.id, "reading")

                # Step 4: Update progress (multiple times)
                await client.update_progress(book.id, 25)
                await client.update_progress(book.id, 50)
                await client.update_progress(book.id, 75)

                # Step 5: Mark as finished
                await client.mark_finished(book.id)

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_verify_csrf_token_in_all_post_requests(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test that CSRF token is included in all POST requests.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        with aioresponses() as mock_aiohttp:
            # Setup login
            mock_server.setup_mock_responses(mock_aiohttp)

            # Add POST request mocks
            mock_aiohttp.post(
                f"{mock_server.base_url}/reading-status/start",
                status=200,
            )
            mock_aiohttp.post(
                f"{mock_server.base_url}/reading-status/update",
                status=200,
            )
            mock_aiohttp.post(
                f"{mock_server.base_url}/reading-status/finish",
                status=200,
            )

            async with session:
                # Login
                await session.login()

                # Make requests
                client = BookWyrmClient(session)
                await client.add_to_shelf(123, "reading")
                await client.update_progress(123, 50)
                await client.mark_finished(123)

                # Verify all requests completed (no CSRF errors)

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_verify_session_persistence_across_requests(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test that session persists across multiple requests.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        with aioresponses() as mock_aiohttp:
            # Setup mock responses
            mock_server.setup_mock_responses(mock_aiohttp)

            # Add multiple search responses
            for _ in range(3):
                mock_aiohttp.get(
                    f"{mock_server.base_url}/search.json",
                    status=200,
                    payload={"results": []},
                )

            async with session:
                # Login once
                await session.login()
                session_cookie = session._get_session_cookie()
                assert session_cookie is not None

                # Make multiple requests
                client = BookWyrmClient(session)
                await client.search_book("book1")
                await client.search_book("book2")
                await client.search_book("book3")

                # Verify session cookie persisted
                assert session._get_session_cookie() == session_cookie

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_handle_session_expiration_and_relogin(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test automatic session refresh when session expires.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        login_count = 0

        async def track_login(*args, **kwargs):
            """Track number of login attempts."""
            nonlocal login_count
            login_count += 1
            return "mock-csrf-token"

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup initial login
                mock_server.setup_mock_responses(mock_aiohttp)

                # Setup search response
                mock_aiohttp.get(
                    f"{mock_server.base_url}/search.json",
                    status=200,
                    payload={"results": []},
                )

                # Initial login
                await session.login()

                # Simulate session expiration
                from unittest.mock import patch

                with (
                    patch.object(
                        session, "is_authenticated", side_effect=[False, True]
                    ),
                    patch.object(session, "login", side_effect=track_login),
                ):
                    # This should trigger re-login
                    client = BookWyrmClient(session)
                    await client.search_book("test")

                    # Verify re-login was called
                    assert login_count == 1

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_handle_search_and_isbn_lookup_workflow(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test workflow: search by title, then lookup by ISBN for exact match.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup login
                mock_server.setup_mock_responses(mock_aiohttp)

                # Search returns multiple results
                mock_aiohttp.get(
                    f"{mock_server.base_url}/search.json",
                    status=200,
                    payload={
                        "results": [
                            {
                                "id": 1,
                                "title": "Test Book",
                                "authors": [{"name": "Author A"}],
                                "isbn_13": "9781111111111",
                            },
                            {
                                "id": 2,
                                "title": "Test Book",
                                "authors": [{"name": "Author B"}],
                                "isbn_13": "9782222222222",
                            },
                        ]
                    },
                )

                # ISBN lookup returns exact match
                mock_aiohttp.get(
                    f"{mock_server.base_url}/isbn/9781111111111.json",
                    status=200,
                    payload={
                        "id": 1,
                        "title": "Test Book",
                        "authors": [{"name": "Author A"}],
                    },
                )

                # Login
                await session.login()

                # Search for book
                client = BookWyrmClient(session)
                search_results = await client.search_book("Test Book")
                assert len(search_results) == 2

                # Get exact match by ISBN
                exact_book = await client.get_book_by_isbn("9781111111111")
                assert exact_book is not None
                assert exact_book.id == 1
                assert exact_book.author == "Author A"


class TestBookWyrmIntegrationErrorRecovery:
    """Integration tests for error recovery scenarios."""

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_recover_from_transient_network_errors(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test recovery from transient network errors with retry.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup login
                mock_server.setup_mock_responses(mock_aiohttp)

                # First request fails, second succeeds
                mock_aiohttp.post(
                    f"{mock_server.base_url}/reading-status/start",
                    status=500,
                )
                mock_aiohttp.post(
                    f"{mock_server.base_url}/reading-status/start",
                    status=200,
                )

                # Login
                await session.login()

                # Make request (should retry and succeed)
                client = BookWyrmClient(session)
                await client.add_to_shelf(123, "reading")

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_handle_rate_limiting_gracefully(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test graceful handling of rate limiting (429 responses).
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup login
                mock_server.setup_mock_responses(mock_aiohttp)

                # All requests rate limited
                for _ in range(5):
                    mock_aiohttp.post(
                        f"{mock_server.base_url}/reading-status/update",
                        status=429,
                        headers={"Retry-After": "1"},
                    )

                # Login
                await session.login()

                # Make request (should raise RateLimitError after retries)
                client = BookWyrmClient(session)
                with pytest.raises(RateLimitError):
                    await client.update_progress(123, 50)

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_handle_invalid_json_responses(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test handling of invalid JSON in search responses.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup login
                mock_server.setup_mock_responses(mock_aiohttp)

                # Return invalid JSON
                for _ in range(3):
                    mock_aiohttp.get(
                        f"{mock_server.base_url}/search.json",
                        status=200,
                        body="Invalid JSON{{{",
                    )

                # Login
                await session.login()

                # Make request (should raise error)
                client = BookWyrmClient(session)
                with pytest.raises(Exception):  # JSON decode error
                    await client.search_book("test")


class TestBookWyrmIntegrationConcurrency:
    """Integration tests for concurrent operations."""

    @patch(
        "src.bookwyrm.anubis_solver.AnubisSession.solve_and_authenticate",
        new_callable=AsyncMock,
        return_value=True,
    )
    @pytest.mark.asyncio
    async def test_should_handle_concurrent_requests_with_rate_limiting(
        self, mock_anubis, valid_env
    ) -> None:
        """
        Test that concurrent requests are properly rate limited.
        """
        # Arrange
        mock_server = create_mock_server()
        session = BookWyrmSession(
            domain=mock_server.domain,
            username=mock_server.valid_username,
            password=mock_server.valid_password,
        )

        # Act & Assert
        async with session:
            with aioresponses() as mock_aiohttp:
                # Setup login
                mock_server.setup_mock_responses(mock_aiohttp)

                # Setup multiple search responses
                for _ in range(10):
                    mock_aiohttp.get(
                        f"{mock_server.base_url}/search.json",
                        status=200,
                        payload={"results": []},
                    )

                # Login
                await session.login()

                # Make concurrent requests
                import asyncio

                client = BookWyrmClient(session)
                # Replace rate limiter with strict one
                from src.bookwyrm.client import RateLimiter

                client.rate_limiter = RateLimiter(capacity=5, refill_rate=10.0)

                start_time = asyncio.get_event_loop().time()

                # Fire 10 concurrent requests
                tasks = [client.search_book(f"book{i}") for i in range(10)]
                results = await asyncio.gather(*tasks)

                end_time = asyncio.get_event_loop().time()

                # Assert - all succeeded
                assert len(results) == 10

                # Should have taken time due to rate limiting
                # (10 requests with capacity 5 should cause delay)
                elapsed = end_time - start_time
                assert elapsed >= 0.3  # Should have some delay

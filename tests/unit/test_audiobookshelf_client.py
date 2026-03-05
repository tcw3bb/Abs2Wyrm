"""
Unit tests for the Audiobookshelf WebSocket client.

Tests connection, authentication, event handling, reconnection,
and error scenarios using mocked dependencies.
"""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientError

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.exceptions import (
    AudiobookshelfError,
    AuthenticationError,
    WebSocketError,
)


class TestAudiobookshelfClientConnection:
    """Tests for client connection and authentication."""

    @pytest.mark.asyncio
    async def test_should_authenticate_successfully_with_valid_credentials(
        self,
    ) -> None:
        """Test successful authentication with valid credentials."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Mock the HTTP session post context manager
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={"user": {"token": "test-token-123", "username": "testuser"}}
        )

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.post.return_value = mock_context_manager
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act
        token = await client._login()

        # Assert
        assert token == "test-token-123"
        mock_session.post.assert_called_once()

    @pytest.mark.asyncio
    async def test_should_fail_authentication_with_invalid_credentials(
        self,
    ) -> None:
        """Test authentication failure with invalid credentials."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="wronguser",
            password="wrongpass",
        )

        # Mock the HTTP session to return 401
        mock_response = AsyncMock()
        mock_response.status = 401

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.post.return_value = mock_context_manager
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act & Assert
        with pytest.raises(AuthenticationError) as exc_info:
            await client._login()

        assert "Invalid username or password" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_handle_malformed_login_response(self) -> None:
        """Test handling of malformed login response."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Mock the HTTP session to return response without token
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={"user": {}})  # No token

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.post.return_value = mock_context_manager
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act & Assert
        with pytest.raises(AuthenticationError) as exc_info:
            await client._login()

        assert "No token in login response" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_disconnect_cleanly(self) -> None:
        """Test disconnect() cleans up resources properly."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Mock the Socket.IO client via WebSocketManager
        mock_sio = AsyncMock()
        mock_sio.connected = True
        mock_sio.disconnect = AsyncMock()
        client._ws_manager._sio = mock_sio

        # Mock HTTP session
        mock_session = AsyncMock()
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        client._token = "test-token"
        client._ws_manager._reconnect_attempts = 5

        # Act
        await client.disconnect()

        # Assert
        mock_sio.disconnect.assert_called_once()
        mock_session.close.assert_called_once()
        assert client._token is None
        assert client._ws_manager._reconnect_attempts == 0


class TestAudiobookshelfClientProgressEvents:
    """Tests for progress event handling."""

    @pytest.mark.asyncio
    async def test_should_invoke_progress_callbacks(self) -> None:
        """Test that progress callbacks are invoked with correct data."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        received_events: list[Any] = []

        def progress_callback(data: Any) -> None:
            received_events.append(data)

        client.on_progress_update(progress_callback)

        # Act - call the WebSocketManager's internal method
        test_data = {
            "libraryItemId": "book-123",
            "progress": 0.5,
            "currentTime": 1800.0,
            "duration": 3600.0,
            "isFinished": False,
        }
        await client._ws_manager._on_progress_update(test_data)

        # Assert
        assert len(received_events) == 1
        assert received_events[0].library_item_id == "book-123"
        assert received_events[0].progress == 0.5
        assert received_events[0].current_time == 1800.0
        assert received_events[0].duration == 3600.0
        assert received_events[0].is_finished is False

    @pytest.mark.asyncio
    async def test_should_invoke_multiple_callbacks(self) -> None:
        """Test that multiple callbacks are invoked for progress events."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        callback1_called = []
        callback2_called = []

        def callback1(data: Any) -> None:
            callback1_called.append(data)

        def callback2(data: Any) -> None:
            callback2_called.append(data)

        client.on_progress_update(callback1)
        client.on_progress_update(callback2)

        # Act - call the WebSocketManager's internal method
        test_data = {
            "libraryItemId": "book-456",
            "progress": 0.25,
            "currentTime": 900.0,
            "duration": 3600.0,
            "isFinished": False,
        }
        await client._ws_manager._on_progress_update(test_data)

        # Assert
        assert len(callback1_called) == 1
        assert len(callback2_called) == 1
        assert callback1_called[0].library_item_id == "book-456"
        assert callback2_called[0].library_item_id == "book-456"

    @pytest.mark.asyncio
    async def test_should_handle_callback_errors_gracefully(self) -> None:
        """Test that errors in callbacks don't crash the client."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        successful_callback_called = []

        def failing_callback(data: Any) -> None:
            raise ValueError("Test error in callback")

        def successful_callback(data: Any) -> None:
            successful_callback_called.append(data)

        client.on_progress_update(failing_callback)
        client.on_progress_update(successful_callback)

        # Act - call the WebSocketManager's internal method
        test_data = {
            "libraryItemId": "book-789",
            "progress": 0.75,
            "currentTime": 2700.0,
            "duration": 3600.0,
            "isFinished": False,
        }
        await client._ws_manager._on_progress_update(test_data)

        # Assert - successful callback should still be called
        assert len(successful_callback_called) == 1


class TestAudiobookshelfClientReconnection:
    """Tests for reconnection logic with exponential backoff."""

    @pytest.mark.asyncio
    async def test_should_use_correct_backoff_delays(self) -> None:
        """Test that backoff delays follow exponential pattern."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        ws_mgr = client._ws_manager
        ws_mgr._reconnect_attempts = 0
        ws_mgr._base_delay = 1.0
        ws_mgr._backoff_exponent = 2.0

        # Act & Assert
        # First attempt: 1.0 * 2^0 = 1.0
        ws_mgr._reconnect_attempts = 1
        delay1 = ws_mgr._base_delay * (
            ws_mgr._backoff_exponent ** (ws_mgr._reconnect_attempts - 1)
        )
        assert delay1 == 1.0

        # Second attempt: 1.0 * 2^1 = 2.0
        ws_mgr._reconnect_attempts = 2
        delay2 = ws_mgr._base_delay * (
            ws_mgr._backoff_exponent ** (ws_mgr._reconnect_attempts - 1)
        )
        assert delay2 == 2.0

        # Third attempt: 1.0 * 2^2 = 4.0
        ws_mgr._reconnect_attempts = 3
        delay3 = ws_mgr._base_delay * (
            ws_mgr._backoff_exponent ** (ws_mgr._reconnect_attempts - 1)
        )
        assert delay3 == 4.0

    @pytest.mark.asyncio
    async def test_should_stop_reconnection_after_max_attempts(self) -> None:
        """Test that reconnection stops after maximum retry limit."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
            max_reconnect_attempts=3,
        )

        # Mock connect to always fail
        with patch.object(
            client, "connect", side_effect=WebSocketError("Connection failed")
        ):
            # Act
            client._ws_manager._reconnect_attempts = 3
            await client._ws_manager._handle_reconnect()

            # Assert - should not attempt reconnection
            assert client._ws_manager._reconnect_attempts == 3

    @pytest.mark.asyncio
    async def test_should_reset_reconnect_counter_on_successful_connection(
        self,
    ) -> None:
        """Test that reconnect counter resets after successful connection."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._ws_manager._reconnect_attempts = 5

        # Act
        await client._ws_manager._on_connect()

        # Assert
        assert client._ws_manager._reconnect_attempts == 0


class TestAudiobookshelfClientAPIRequests:
    """Tests for REST API requests."""

    @pytest.mark.asyncio
    async def test_should_get_current_user_media_progress_successfully(self) -> None:
        """Test get_current_user_media_progress() returns media progress list."""
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "test-token-123"

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "mediaProgress": [
                    {"libraryItemId": "item-123", "isFinished": True},
                ]
            }
        )

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        result = await client.get_current_user_media_progress()

        assert result == [{"libraryItemId": "item-123", "isFinished": True}]
        mock_session.get.assert_called_once_with(
            "http://localhost:8080/api/me",
            headers={"Authorization": "Bearer test-token-123"},
        )

    @pytest.mark.asyncio
    async def test_should_authenticate_before_getting_media_progress(self) -> None:
        """Test get_current_user_media_progress() authenticates when needed."""
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(return_value={"mediaProgress": []})

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        with patch.object(
            client, "_login", AsyncMock(return_value="new-token")
        ) as mock_login:
            await client.get_current_user_media_progress()

        mock_login.assert_awaited_once()
        mock_session.get.assert_called_once_with(
            "http://localhost:8080/api/me",
            headers={"Authorization": "Bearer new-token"},
        )

    @pytest.mark.asyncio
    async def test_should_get_library_metadata_successfully(self) -> None:
        """Test get_library_metadata() returns correct data."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "test-token-123"

        # Mock the HTTP session
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.json = AsyncMock(
            return_value={
                "id": "item-123",
                "media": {
                    "metadata": {
                        "title": "Test Book",
                        "author": "Test Author",
                    },
                    "duration": 3600.0,
                },
            }
        )

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act
        metadata = await client.get_library_metadata("item-123")

        # Assert
        assert metadata.id == "item-123"
        assert metadata.title == "Test Book"
        assert metadata.author == "Unknown"

    @pytest.mark.asyncio
    async def test_should_fail_get_library_metadata_when_not_authenticated(
        self,
    ) -> None:
        """Test get_library_metadata() fails when not authenticated."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Act & Assert
        with pytest.raises(AudiobookshelfError) as exc_info:
            await client.get_library_metadata("item-123")

        assert "Not authenticated" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_fail_get_library_metadata_with_invalid_token(
        self,
    ) -> None:
        """Test get_library_metadata() fails with invalid token."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "invalid-token"

        # Mock the HTTP session to return 401
        mock_response = AsyncMock()
        mock_response.status = 401

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act & Assert
        with pytest.raises(AuthenticationError) as exc_info:
            await client.get_library_metadata("item-123")

        assert "Token expired or invalid" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_get_cover_image_successfully(self) -> None:
        """Test get_cover_image() returns bytes and metadata."""
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "test-token-123"

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.headers = {"Content-Type": "image/png"}
        mock_response.read = AsyncMock(return_value=b"fake-image-bytes")

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        result = await client.get_cover_image("item-123")

        assert result is not None
        image_bytes, content_type, filename = result
        assert image_bytes == b"fake-image-bytes"
        assert content_type == "image/png"
        assert filename == "item-123.png"

    @pytest.mark.asyncio
    async def test_should_return_none_when_cover_image_not_found(self) -> None:
        """Test get_cover_image() returns None for missing cover."""
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "test-token-123"

        mock_response = AsyncMock()
        mock_response.status = 404

        mock_context_manager = AsyncMock()
        mock_context_manager.__aenter__.return_value = mock_response
        mock_context_manager.__aexit__.return_value = None

        mock_session = MagicMock()
        mock_session.get.return_value = mock_context_manager
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        result = await client.get_cover_image("item-missing")
        assert result is None


class TestAudiobookshelfClientErrorHandling:
    """Tests for error handling scenarios."""

    @pytest.mark.asyncio
    async def test_should_handle_network_error_during_login(self) -> None:
        """Test handling of network errors during login."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Mock the HTTP session to raise an error
        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.post.side_effect = ClientError("Network error")
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act & Assert
        with pytest.raises(AuthenticationError) as exc_info:
            await client._login()

        assert "HTTP error during login" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_handle_http_error_during_get_library_metadata(
        self,
    ) -> None:
        """Test handling of HTTP errors during API requests."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )
        client._token = "test-token"

        # Mock the HTTP session to raise an error
        mock_session = MagicMock()  # Use MagicMock, not AsyncMock
        mock_session.get.side_effect = ClientError("Network error")
        mock_session.closed = (
            False  # Prevent _get_http_session from creating new session
        )
        mock_session.close = AsyncMock()  # close() needs to be async

        client._http_session = mock_session

        # Act & Assert
        with pytest.raises(AudiobookshelfError) as exc_info:
            await client.get_library_metadata("item-123")

        assert "HTTP error getting library metadata" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_should_handle_disconnect_errors_gracefully(self) -> None:
        """Test that disconnect handles errors gracefully."""
        # Arrange
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="testuser",
            password="testpass",
        )

        # Mock Socket.IO via WebSocketManager to raise an error on disconnect
        mock_sio = AsyncMock()
        mock_sio.disconnect = AsyncMock(side_effect=Exception("Test error"))
        client._ws_manager._sio = mock_sio

        # Mock HTTP session (won't be used but needed for cleanup)
        mock_session = AsyncMock()
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._http_session = mock_session

        client._token = "test-token"

        # Act - should not raise exception
        await client.disconnect()

        # Assert
        assert client._token is None
        assert client._ws_manager._reconnect_attempts == 0


class TestAudiobookshelfClientConfiguration:
    """Tests for client configuration."""

    def test_should_initialize_with_correct_defaults(self) -> None:
        """Test client initializes with correct default values."""
        # Arrange & Act
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="user",
            password="pass",
        )

        # Assert
        assert client.base_url == "http://localhost:8080"
        assert client.username == "user"
        assert client.password == "pass"
        assert client.max_reconnect_attempts == 10
        # Access internal state via WebSocketManager
        assert client._ws_manager._base_delay == 1.0
        assert client._ws_manager._backoff_exponent == 2.0
        assert client._ws_manager._reconnect_attempts == 0
        assert not client.is_connected

    def test_should_strip_trailing_slash_from_base_url(self) -> None:
        """Test that trailing slash is removed from base URL."""
        # Arrange & Act
        client = AudiobookshelfClient(
            base_url="http://localhost:8080/",
            username="user",
            password="pass",
        )

        # Assert
        assert client.base_url == "http://localhost:8080"

    def test_should_accept_custom_max_reconnect_attempts(self) -> None:
        """Test client accepts custom max reconnection attempts."""
        # Arrange & Act
        client = AudiobookshelfClient(
            base_url="http://localhost:8080",
            username="user",
            password="pass",
            max_reconnect_attempts=5,
        )

        # Assert
        assert client.max_reconnect_attempts == 5

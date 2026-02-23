"""Audiobookshelf WebSocket connection management."""

import asyncio
import importlib
import logging
from collections.abc import Callable, Coroutine
from datetime import datetime
from typing import Any

from src.audiobookshelf.callbacks import invoke_callbacks
from src.audiobookshelf.exceptions import WebSocketError
from src.audiobookshelf.models import ProgressUpdate

socketio = importlib.import_module("socketio")

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages Socket.IO WebSocket connection to Audiobookshelf.

    Handles connection, event listening, and automatic reconnection
    with exponential backoff.
    """

    def __init__(
        self,
        base_url: str,
        max_reconnect_attempts: int = 10,
        reconnect_callback: Callable[[], Coroutine[Any, Any, str]] | None = None,
    ) -> None:
        """
        Initialize WebSocket manager.

        Args:
            base_url: Base URL of the Audiobookshelf server.
            max_reconnect_attempts: Maximum reconnection attempts.
            reconnect_callback: Async callback to call for reconnection (should return token).
        """
        self.base_url = base_url
        self.max_reconnect_attempts = max_reconnect_attempts
        self._reconnect_callback = reconnect_callback

        self._sio: Any | None = None
        self._reconnect_attempts = 0
        self._base_delay = 1.0
        self._backoff_exponent = 2.0
        self._max_reconnect_delay = 16.0

        self._progress_callbacks: list[Callable[[ProgressUpdate], None]] = []
        self.last_activity: dict[str, datetime] = {}

    @property
    def is_connected(self) -> bool:
        """Check if WebSocket is currently connected."""
        return self._sio is not None and self._sio.connected

    async def connect(self, token: str) -> None:
        """
        Connect to WebSocket server with JWT token.

        Args:
            token: JWT authentication token.

        Raises:
            WebSocketError: If connection fails.
        """
        # Create Socket.IO client with debug logging enabled
        self._sio = socketio.AsyncClient(
            reconnection=False,  # We handle reconnection ourselves
            logger=True,
            engineio_logger=True,
        )

        # Register event handlers
        self._sio.on("connect", self._on_connect)
        self._sio.on("disconnect", self._on_disconnect)
        self._sio.on("connect_error", self._on_connect_error)

        # Register handlers for known Audiobookshelf events
        self._sio.on("user_media_progress_updated", self._on_progress_update)
        self._sio.on(
            "user_item_progress_updated", self._on_progress_update
        )  # Alternative event name
        self._sio.on("item_updated", self._on_any_event)
        self._sio.on("current_user_token_update", self._on_any_event)

        # Catch-all event handler for unhandled events
        @self._sio.event
        async def message(data: dict[str, Any]) -> None:
            logger.info(f"Received unhandled 'message' event: {data}")

        @self._sio.event
        async def __any__(event: str, *args: object) -> None:
            """Catch-all for any unregistered event."""
            logger.info(f"Received unregistered event '{event}': {args}")

        # Connect to server with JWT token
        try:
            await self._sio.connect(
                self.base_url,
                auth={"token": token},
                transports=["websocket"],
            )
        except Exception as e:
            raise WebSocketError(f"Failed to connect to WebSocket: {e}") from e

    async def disconnect(self) -> None:
        """
        Disconnect from the WebSocket server.

        Cleans up Socket.IO resources.
        """
        if self._sio is not None:
            try:
                await self._sio.disconnect()
            except Exception as e:
                logger.warning(f"Error disconnecting Socket.IO client: {e}")
            finally:
                self._sio = None

        self._reconnect_attempts = 0
        logger.info("Disconnected from Audiobookshelf WebSocket")

    def on_progress_update(self, callback: Callable[[ProgressUpdate], None]) -> None:
        """
        Register a callback for progress update events.

        Args:
            callback: Function to call when progress is updated.
                      Receives ProgressUpdate model with validated data.
                      Can be sync or async function.
        """
        self._progress_callbacks.append(callback)
        logger.debug(f"Registered progress callback: {callback.__name__}")

    async def _on_any_event(self, event: str, *args: Any) -> None:
        """
        Catch-all event handler to log all received events.

        This helps debug what events Audiobookshelf is actually sending.
        """
        logger.info(f"Received Socket.IO event: {event}, args: {args}")

    async def _on_connect(self) -> None:
        """Handle successful connection to WebSocket server."""
        self._reconnect_attempts = 0
        logger.info("Connected to Audiobookshelf WebSocket")

    async def _on_disconnect(self) -> None:
        """Handle disconnection from WebSocket server."""
        logger.warning("Disconnected from Audiobookshelf WebSocket")
        await self._handle_reconnect()

    async def _on_connect_error(self, data: Any) -> None:
        """Handle connection error."""
        logger.error(f"Connection error: {data}")
        await self._handle_reconnect()

    async def _on_progress_update(self, data: dict[str, Any]) -> None:
        """
        Handle user_media_progress_updated event.

        Args:
            data: Progress update data from Audiobookshelf.
        """
        try:
            # Parse and validate progress update
            progress_update = ProgressUpdate(**data)
            logger.debug(f"Progress update: {progress_update}")

            # Track last activity for pause detection
            self.last_activity[progress_update.library_item_id] = (
                progress_update.timestamp
            )

            # Call all registered callbacks
            await invoke_callbacks(
                self._progress_callbacks,
                progress_update,
                context="progress callback",
            )

        except Exception as e:
            logger.error(f"Failed to parse progress update: {e}", exc_info=True)

    async def _handle_reconnect(self) -> None:
        """
        Handle reconnection with exponential backoff.

        Attempts to reconnect up to max_reconnect_attempts times.
        Uses exponential backoff between attempts.
        """
        if self._reconnect_attempts >= self.max_reconnect_attempts:
            logger.error(
                f"Max reconnection attempts ({self.max_reconnect_attempts}) reached"
            )
            return

        self._reconnect_attempts += 1

        # Calculate delay with exponential backoff, capped at max delay
        delay = min(
            self._base_delay
            * (self._backoff_exponent ** (self._reconnect_attempts - 1)),
            self._max_reconnect_delay,
        )

        logger.info(
            f"Reconnecting in {delay:.1f}s "
            f"(attempt {self._reconnect_attempts}/{self.max_reconnect_attempts})"
        )

        await asyncio.sleep(delay)

        try:
            if self._reconnect_callback is not None:
                # Get new token via callback and reconnect
                token = await self._reconnect_callback()
                await self.connect(token)
            else:
                logger.error("No reconnect callback provided, cannot reconnect")
        except Exception as e:
            logger.error(f"Reconnection attempt {self._reconnect_attempts} failed: {e}")
            await self._handle_reconnect()

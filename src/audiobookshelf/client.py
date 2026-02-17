"""
Audiobookshelf WebSocket client for real-time progress updates.

This client uses Socket.IO to connect to Audiobookshelf and listen for
user_media_progress_updated events. It handles authentication, reconnection,
and event callbacks.
"""

import asyncio
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any, Callable, Optional

import aiohttp
import socketio  # type: ignore

from src.audiobookshelf.exceptions import (
    AudiobookshelfError,
    AuthenticationError,
    WebSocketError,
)
from src.audiobookshelf.models import LibraryMetadata, ProgressUpdate

if TYPE_CHECKING:
    from src.database.models import User

logger = logging.getLogger(__name__)


class AudiobookshelfClient:
    """
    Client for connecting to Audiobookshelf WebSocket API.

    Handles authentication, connection management, event listening,
    and automatic reconnection with exponential backoff.
    """

    def __init__(
        self,
        base_url: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        api_key: Optional[str] = None,
        max_reconnect_attempts: int = 10,
    ) -> None:
        """
        Initialize the Audiobookshelf client.

        Args:
            base_url: Base URL of the Audiobookshelf server (e.g., http://localhost:8080)
            username: Username for authentication (required if not using api_key)
            password: Password for authentication (required if not using api_key)
            api_key: API key/token for authentication (alternative to username/password)
            max_reconnect_attempts: Maximum number of reconnection attempts (default: 10)
        """
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.api_key = api_key
        self.max_reconnect_attempts = max_reconnect_attempts

        # Validate authentication credentials
        if not api_key and not (username and password):
            raise ValueError(
                "Either api_key or both username and password must be provided"
            )

        # Authentication
        self._token: Optional[str] = None

        # Socket.IO client
        self._sio: Optional[socketio.AsyncClient] = None

        # Reconnection state
        self._reconnect_attempts = 0
        self._base_delay = 1.0  # Base delay for exponential backoff
        self._backoff_exponent = 2.0
        self._max_reconnect_delay = 16.0  # Maximum delay between retries

        # Event callbacks
        self._progress_callbacks: list[Callable[[ProgressUpdate], None]] = []

        # Track last activity per library item for pause detection
        self.last_activity: dict[str, datetime] = {}

        # HTTP session for REST API calls
        self._http_session: Optional[aiohttp.ClientSession] = None

    @classmethod
    def from_user(
        cls, user: "User", abs_url: str, max_reconnect_attempts: int = 10
    ) -> "AudiobookshelfClient":
        """
        Create an AudiobookshelfClient from a User instance.

        Args:
            user: User instance with ABS credentials.
            abs_url: Base URL of the Audiobookshelf server.
            max_reconnect_attempts: Maximum WebSocket reconnection attempts.

        Returns:
            Configured AudiobookshelfClient instance.

        Raises:
            ValueError: If user is missing required ABS credentials.
            EncryptionError: If password decryption fails.

        Example:
            >>> from src.config import get_settings
            >>> settings = get_settings()
            >>> client = AudiobookshelfClient.from_user(user, settings.abs_url)
        """
        from src.database.encryption import EncryptionError, decrypt_password

        try:
            # Determine authentication method
            password: Optional[str] = None
            api_key: Optional[str] = None
            username: str = str(user.username)

            if user.abs_password is not None:
                password = decrypt_password(bytes(user.abs_password))
            elif user.abs_api_key is not None:
                api_key = decrypt_password(bytes(user.abs_api_key))
            else:
                raise ValueError(
                    f"User {user.id} ({username}) has no ABS password or API key"
                )

            # Create and return client
            client = cls(
                base_url=abs_url,
                username=username if password else None,
                password=password,
                api_key=api_key,
                max_reconnect_attempts=max_reconnect_attempts,
            )

            logger.debug(
                f"Created AudiobookshelfClient for user {user.id} ({username})"
            )
            return client

        except EncryptionError as e:
            logger.error(
                f"Failed to decrypt credentials for user {user.id} ({user.username}): {e}"
            )
            raise
        except Exception as e:
            logger.error(
                f"Failed to create AudiobookshelfClient for user {user.id} "
                f"({user.username}): {e}",
                exc_info=True,
            )
            raise

    async def _get_http_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session for REST API calls."""
        if self._http_session is None or self._http_session.closed:
            self._http_session = aiohttp.ClientSession()
        return self._http_session

    async def _login(self) -> str:
        """
        Authenticate with Audiobookshelf and get JWT token.

        If api_key is provided, uses it directly. Otherwise performs
        username/password login to obtain a token.

        Returns:
            JWT token for WebSocket authentication

        Raises:
            AuthenticationError: If login fails
        """
        # If API key is provided, use it directly
        if self.api_key:
            logger.info("Using API key for Audiobookshelf authentication")
            return self.api_key

        # Otherwise, perform username/password login
        session = await self._get_http_session()

        try:
            async with session.post(
                f"{self.base_url}/login",
                json={"username": self.username, "password": self.password},
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    token = data.get("user", {}).get("token")
                    if token is None:
                        raise AuthenticationError("No token in login response")
                    logger.info("Successfully authenticated with Audiobookshelf")
                    token_str: str = str(token)
                    return token_str
                elif response.status == 401:
                    raise AuthenticationError("Invalid username or password")
                else:
                    raise AuthenticationError(
                        f"Login failed with status {response.status}"
                    )
        except aiohttp.ClientError as e:
            raise AuthenticationError(f"HTTP error during login: {e}") from e

    async def connect(self) -> None:
        """
        Connect to the Audiobookshelf WebSocket server.

        Performs authentication and establishes WebSocket connection.

        Raises:
            AuthenticationError: If authentication fails
            WebSocketError: If connection fails
        """
        # Get JWT token
        self._token = await self._login()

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

        # Catch-all event handler (python-socketio uses '*' for namespace, not event wildcard)
        # We need to register a default handler for unhandled events
        @self._sio.event
        async def message(data):
            logger.info(f"Received unhandled 'message' event: {data}")

        @self._sio.event
        async def __any__(event, *args):
            """Catch-all for any unregistered event"""
            logger.info(f"Received unregistered event '{event}': {args}")

        # Connect to server with JWT token
        try:
            await self._sio.connect(
                self.base_url,
                auth={"token": self._token},
                transports=["websocket"],
            )
        except Exception as e:
            raise WebSocketError(f"Failed to connect to WebSocket: {e}") from e

    async def disconnect(self) -> None:
        """
        Disconnect from the Audiobookshelf WebSocket server.

        Cleans up resources and closes connections.
        """
        if self._sio is not None:
            try:
                await self._sio.disconnect()
            except Exception as e:
                logger.warning(f"Error disconnecting Socket.IO client: {e}")

        if self._http_session is not None and not self._http_session.closed:
            await self._http_session.close()

        self._token = None
        self._reconnect_attempts = 0
        logger.info("Disconnected from Audiobookshelf")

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
            data: Progress update data from Audiobookshelf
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
            for callback in self._progress_callbacks:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(progress_update)
                    else:
                        callback(progress_update)
                except Exception as e:
                    logger.error(
                        f"Error in progress callback {callback.__name__}: {e}",
                        exc_info=True,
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
            f"Reconnecting in {delay:.1f}s (attempt {self._reconnect_attempts}/{self.max_reconnect_attempts})"
        )

        await asyncio.sleep(delay)

        try:
            await self.connect()
        except Exception as e:
            logger.error(f"Reconnection attempt {self._reconnect_attempts} failed: {e}")
            await self._handle_reconnect()

    async def get_library_metadata(self, library_item_id: str) -> LibraryMetadata:
        """
        Get metadata for a library item.

        Args:
            library_item_id: ID of the library item

        Returns:
            Parsed and validated library metadata

        Raises:
            AudiobookshelfError: If request fails
            AuthenticationError: If token is expired or invalid
        """
        if not self._token:
            raise AudiobookshelfError("Not authenticated")

        session = await self._get_http_session()

        try:
            headers = {"Authorization": f"Bearer {self._token}"}
            async with session.get(
                f"{self.base_url}/api/items/{library_item_id}",
                headers=headers,
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return self._parse_library_metadata(data)
                elif response.status == 401:
                    # Clear token to force re-authentication
                    self._token = None
                    raise AuthenticationError("Token expired or invalid")
                elif response.status == 404:
                    raise AudiobookshelfError(
                        f"Library item {library_item_id} not found"
                    )
                else:
                    raise AudiobookshelfError(
                        f"Failed to get library metadata: {response.status}"
                    )
        except aiohttp.ClientError as e:
            raise AudiobookshelfError(
                f"HTTP error getting library metadata: {e}"
            ) from e

    def _parse_library_metadata(self, data: dict[str, Any]) -> LibraryMetadata:
        """
        Parse raw API response into LibraryMetadata model.

        Args:
            data: Raw library item data from API

        Returns:
            Parsed and validated LibraryMetadata
        """
        media = data.get("media", {})
        metadata = media.get("metadata", {})

        # Extract author - handle both authorName (string) and authors (array)
        author = metadata.get("authorName")
        if not author:
            # Try authors array
            authors = metadata.get("authors", [])
            if isinstance(authors, list) and len(authors) > 0:
                # Get first author's name
                first_author = authors[0]
                if isinstance(first_author, dict):
                    author = first_author.get("name", "Unknown")
                elif isinstance(first_author, str):
                    author = first_author
                else:
                    author = "Unknown"
            else:
                author = "Unknown"

        return LibraryMetadata(
            id=data.get("id", ""),
            title=metadata.get("title", "Unknown"),
            author=author,
            isbn=metadata.get("isbn"),
            asin=metadata.get("asin"),
        )

    async def get_library_items(self, library_id: str | None = None) -> list[dict]:
        """
        Get all library items (books) from Audiobookshelf.

        Args:
            library_id: Optional library ID filter

        Returns:
            List of library item dicts with metadata

        Example response:
            [
                {
                    "id": "abc123",
                    "media": {
                        "metadata": {
                            "title": "Dune",
                            "author": "Frank Herbert",
                            "isbn": "9780441013593"
                        }
                    },
                    "duration": 18720.0
                }
            ]

        Raises:
            AudiobookshelfError: If request fails
            AuthenticationError: If token is expired or invalid
        """
        if not self._token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_http_session()

        try:
            # GET /api/libraries/{library_id}/items or /api/items
            url = f"{self.base_url}/api/items"
            headers = {"Authorization": f"Bearer {self._token}"}

            async with session.get(url, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    return data.get("libraryItems", [])
                elif response.status == 401:
                    raise AuthenticationError("Token expired or invalid")
                else:
                    raise AudiobookshelfError(
                        f"Failed to get library items: {response.status}"
                    )

        except aiohttp.ClientError as e:
            raise AudiobookshelfError(f"HTTP error getting library items: {e}") from e

    @property
    def is_connected(self) -> bool:
        """Check if client is currently connected."""
        return self._sio is not None and self._sio.connected

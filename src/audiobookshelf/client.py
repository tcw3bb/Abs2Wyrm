"""
Audiobookshelf WebSocket client for real-time progress updates.

This client uses Socket.IO to connect to Audiobookshelf and listen for
user_media_progress_updated events. It handles authentication, reconnection,
and event callbacks.
"""

import asyncio
import importlib
import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

import aiohttp

socketio = importlib.import_module("socketio")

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
        username: str | None = None,
        password: str | None = None,
        api_key: str | None = None,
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
        self._token: str | None = None

        # Socket.IO client
        self._sio: Any | None = None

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
        self._http_session: aiohttp.ClientSession | None = None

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
            password: str | None = None
            api_key: str | None = None
            username: str = str(user.username)

            if user.abs_password is not None:
                password = decrypt_password(cast(bytes, user.abs_password))
            elif user.abs_api_key is not None:
                api_key = decrypt_password(cast(bytes, user.abs_api_key))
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
                if response.status == 401:
                    raise AuthenticationError("Invalid username or password")
                raise AuthenticationError(f"Login failed with status {response.status}")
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
        async def message(data: dict) -> None:
            logger.info(f"Received unhandled 'message' event: {data}")

        @self._sio.event
        async def __any__(event: str, *args: object) -> None:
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
                if response.status == 401:
                    # Clear token to force re-authentication
                    self._token = None
                    raise AuthenticationError("Token expired or invalid")
                if response.status == 404:
                    raise AudiobookshelfError(
                        f"Library item {library_item_id} not found"
                    )
                raise AudiobookshelfError(
                    f"Failed to get library metadata: {response.status}"
                )
        except aiohttp.ClientError as e:
            raise AudiobookshelfError(
                f"HTTP error getting library metadata: {e}"
            ) from e

    async def get_cover_image(
        self, library_item_id: str
    ) -> tuple[bytes, str, str] | None:
        """
        Download cover image bytes for a library item.

        Args:
            library_item_id: ID of the library item.

        Returns:
            Tuple of (image_bytes, content_type, filename) or None if no cover.

        Raises:
            AudiobookshelfError: If request fails for non-404 errors.
        """
        if not self._token:
            self._token = await self._login()

        session = await self._get_http_session()
        headers = {"Authorization": f"Bearer {self._token}"}
        cover_url = f"{self.base_url}/api/items/{library_item_id}/cover"

        try:
            async with session.get(cover_url, headers=headers) as response:
                if response.status == 404:
                    return None
                if response.status == 401:
                    self._token = None
                    raise AuthenticationError("Token expired or invalid")
                if response.status != 200:
                    raise AudiobookshelfError(
                        f"Failed to get cover image: {response.status}"
                    )

                image_bytes = await response.read()
                if not image_bytes:
                    return None

                raw_content_type = response.headers.get("Content-Type", "")
                content_type = raw_content_type.split(";", 1)[0].strip().lower()
                extension_map = {
                    "image/jpeg": "jpg",
                    "image/jpg": "jpg",
                    "image/png": "png",
                    "image/webp": "webp",
                    "image/gif": "gif",
                }
                extension = extension_map.get(content_type, "jpg")
                filename = f"{library_item_id}.{extension}"
                normalized_type = content_type or "image/jpeg"

                return image_bytes, normalized_type, filename
        except aiohttp.ClientError as e:
            raise AudiobookshelfError(f"HTTP error getting cover image: {e}") from e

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

        item_id = data.get("id", "")
        cover_path = (
            metadata.get("coverPath")
            or metadata.get("cover")
            or media.get("coverPath")
            or data.get("coverPath")
        )
        cover_url = self._build_abs_cover_url(item_id, cover_path)

        # Extract duration from media
        duration = media.get("duration")

        # Extract publisher - handle both string and array
        publisher = metadata.get("publisher")
        if not publisher:
            publishers = metadata.get("publishers", [])
            if isinstance(publishers, list) and len(publishers) > 0:
                publisher = publishers[0] if isinstance(publishers[0], str) else None

        # Extract published year
        published_year = metadata.get("publishedYear") or metadata.get("publishDate")
        if published_year and not isinstance(published_year, str):
            published_year = str(published_year)

        return LibraryMetadata(
            id=data.get("id", ""),
            title=metadata.get("title", "Unknown"),
            author=author,
            isbn=metadata.get("isbn"),
            asin=metadata.get("asin"),
            cover_url=cover_url,
            duration=duration,
            description=metadata.get("description"),
            subtitle=metadata.get("subtitle"),
            publisher=publisher,
            published_year=published_year,
        )

    def _build_abs_cover_url(self, item_id: str, cover_path: str | None) -> str | None:
        """Build an absolute Audiobookshelf cover URL when possible."""
        if cover_path and isinstance(cover_path, str):
            if cover_path.startswith(("http://", "https://")):
                return cover_path
            normalized = cover_path if cover_path.startswith("/") else f"/{cover_path}"
            return f"{self.base_url}{normalized}"

        if item_id:
            return f"{self.base_url}/api/items/{item_id}/cover"

        return None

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
                    return data.get("libraryItems", [])  # type: ignore[no-any-return]
                if response.status == 401:
                    raise AuthenticationError("Token expired or invalid")
                raise AudiobookshelfError(
                    f"Failed to get library items: {response.status}"
                )

        except aiohttp.ClientError as e:
            raise AudiobookshelfError(f"HTTP error getting library items: {e}") from e

    async def match_library_item(
        self,
        library_item_id: str,
        provider: str = "audible",
        override_cover: bool = True,
        override_details: bool = True,
    ) -> dict[str, Any]:
        """
        Trigger Quick Match to fetch metadata from external provider.

        This calls Audiobookshelf's "Quick Match" feature to fetch metadata
        from providers like Audible, Google Books, iTunes, etc.

        Requires admin privileges.

        Args:
            library_item_id: ABS library item ID
            provider: Metadata provider (audible, google, itunes, openlibrary, audnexus, fantlab)
            override_cover: Replace existing cover image
            override_details: Replace existing metadata

        Returns:
            {"updated": true} or {"warning": "No match found"}

        Raises:
            AudiobookshelfError: If request fails or admin privileges required
            AuthenticationError: If not authenticated
        """
        if not self._token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_http_session()
        headers = {"Authorization": f"Bearer {self._token}"}

        try:
            async with session.post(
                f"{self.base_url}/api/items/{library_item_id}/match",
                headers=headers,
                json={
                    "provider": provider,
                    "overrideCover": override_cover,
                    "overrideDetails": override_details,
                },
            ) as response:
                if response.status == 200:
                    return await response.json()  # type: ignore[no-any-return]
                if response.status == 403:
                    raise AudiobookshelfError(
                        "Admin privileges required for metadata matching"
                    )
                text = await response.text()
                raise AudiobookshelfError(f"Match failed ({response.status}): {text}")

        except aiohttp.ClientError as e:
            raise AudiobookshelfError(f"HTTP error during metadata match: {e}") from e

    async def scan_library_item(self, library_item_id: str) -> dict[str, Any]:
        """
        Rescan library item files to update metadata.

        Rescans the audiobook files on disk to detect duration, chapters, etc.

        Requires admin privileges.
        Does NOT work for single-file audiobooks.

        Args:
            library_item_id: ABS library item ID

        Returns:
            {"result": "UPDATED"} (or NOTHING, ADDED, REMOVED, UPTODATE)

        Raises:
            AudiobookshelfError: If request fails or not supported
            AuthenticationError: If not authenticated
        """
        if not self._token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_http_session()
        headers = {"Authorization": f"Bearer {self._token}"}

        try:
            async with session.post(
                f"{self.base_url}/api/items/{library_item_id}/scan",
                headers=headers,
            ) as response:
                if response.status == 200:
                    return await response.json()  # type: ignore[no-any-return]
                if response.status == 403:
                    raise AudiobookshelfError("Admin privileges required for scanning")
                if response.status == 500:
                    raise AudiobookshelfError("Cannot scan single-file library items")
                text = await response.text()
                raise AudiobookshelfError(f"Scan failed ({response.status}): {text}")

        except aiohttp.ClientError as e:
            raise AudiobookshelfError(f"HTTP error during library scan: {e}") from e

    @property
    def is_connected(self) -> bool:
        """Check if client is currently connected."""
        return self._sio is not None and self._sio.connected

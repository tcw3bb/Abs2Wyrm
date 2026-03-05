"""
Audiobookshelf client for real-time progress updates and library operations.

This client combines:
- Socket.IO WebSocket for real-time progress events
- REST API for library metadata and cover images
- Authentication with username/password or API key
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, cast

import aiohttp

from src.audiobookshelf.auth import get_or_create_http_session, login
from src.audiobookshelf.exceptions import AudiobookshelfError, AuthenticationError
from src.audiobookshelf.library_api import LibraryAPI
from src.audiobookshelf.models import LibraryMetadata, ProgressUpdate
from src.audiobookshelf.websocket import WebSocketManager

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

        # HTTP session for REST API calls
        self._http_session: aiohttp.ClientSession | None = None

        # WebSocket manager for real-time events
        self._ws_manager = WebSocketManager(
            base_url=self.base_url,
            max_reconnect_attempts=max_reconnect_attempts,
            reconnect_callback=self._login,
        )

        # Library API for REST operations
        self._library_api = LibraryAPI(
            base_url=self.base_url,
            get_token=lambda: self._token,
            get_session=self._get_http_session,
            login=self._login,
        )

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
        self._http_session = await get_or_create_http_session(self._http_session)
        return self._http_session

    async def _login(self) -> str:
        """
        Authenticate with Audiobookshelf and get JWT token.

        Returns:
            JWT token for authentication.

        Raises:
            AuthenticationError: If login fails.
        """
        session = await self._get_http_session()
        self._token = await login(
            base_url=self.base_url,
            username=self.username,
            password=self.password,
            api_key=self.api_key,
            http_session=session,
        )
        return self._token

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

        # Connect WebSocket with token
        await self._ws_manager.connect(self._token)

    async def disconnect(self) -> None:
        """
        Disconnect from the Audiobookshelf WebSocket server.

        Cleans up resources and closes connections.
        """
        await self._ws_manager.disconnect()

        if self._http_session is not None and not self._http_session.closed:
            await self._http_session.close()

        self._token = None
        logger.info("Disconnected from Audiobookshelf")

    def on_progress_update(self, callback: Callable[[ProgressUpdate], None]) -> None:
        """
        Register a callback for progress update events.

        Args:
            callback: Function to call when progress is updated.
                      Receives ProgressUpdate model with validated data.
                      Can be sync or async function.
        """
        self._ws_manager.on_progress_update(callback)

    @property
    def last_activity(self) -> dict[str, datetime]:
        """Track last activity per library item for pause detection."""
        return self._ws_manager.last_activity

    @property
    def is_connected(self) -> bool:
        """Check if client is currently connected."""
        return self._ws_manager.is_connected

    # REST API delegation methods

    async def get_current_user_media_progress(self) -> list[dict[str, Any]]:
        """Get current authenticated user's media progress entries."""
        if not self._token:
            self._token = await self._login()

        session = await self._get_http_session()
        headers = {"Authorization": f"Bearer {self._token}"}

        try:
            async with session.get(
                f"{self.base_url}/api/me", headers=headers
            ) as response:
                if response.status == 401:
                    raise AuthenticationError("Token expired or invalid")
                if response.status != 200:
                    raise AudiobookshelfError(
                        f"Failed to get current user data: {response.status}"
                    )
                data = await response.json()
        except aiohttp.ClientError as e:
            raise AudiobookshelfError(
                f"HTTP error getting current user media progress: {e}"
            ) from e

        media_progress = data.get("mediaProgress", [])
        if not isinstance(media_progress, list):
            logger.warning("Audiobookshelf /api/me returned non-list mediaProgress")
            return []

        return cast(list[dict[str, Any]], media_progress)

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
        return await self._library_api.get_library_metadata(library_item_id)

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
        return await self._library_api.get_cover_image(library_item_id)

    async def get_library_items(self, library_id: str | None = None) -> list[dict]:
        """
        Get all library items (books) from Audiobookshelf.

        Args:
            library_id: Optional library ID filter

        Returns:
            List of library item dicts with metadata

        Raises:
            AudiobookshelfError: If request fails
            AuthenticationError: If token is expired or invalid
        """
        return await self._library_api.get_library_items(library_id)

    async def match_library_item(
        self,
        library_item_id: str,
        provider: str = "audible",
        override_cover: bool = True,
        override_details: bool = True,
    ) -> dict[str, Any]:
        """
        Trigger Quick Match to fetch metadata from external provider.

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
        return await self._library_api.match_library_item(
            library_item_id, provider, override_cover, override_details
        )

    async def scan_library_item(self, library_item_id: str) -> dict[str, Any]:
        """
        Rescan library item files to update metadata.

        Args:
            library_item_id: ABS library item ID

        Returns:
            {"result": "UPDATED"} (or NOTHING, ADDED, REMOVED, UPTODATE)

        Raises:
            AudiobookshelfError: If request fails or not supported
            AuthenticationError: If not authenticated
        """
        return await self._library_api.scan_library_item(library_item_id)

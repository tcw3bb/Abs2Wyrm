"""Audiobookshelf REST API operations for library items."""

import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from src.audiobookshelf.exceptions import (
    AudiobookshelfError,
    AuthenticationError,
)
from src.audiobookshelf.metadata_parser import parse_library_metadata
from src.audiobookshelf.models import LibraryMetadata

if TYPE_CHECKING:
    from collections.abc import Callable, Coroutine

logger = logging.getLogger(__name__)


class LibraryAPI:
    """REST API client for Audiobookshelf library operations.

    Handles metadata retrieval, cover images, and library item operations.
    """

    def __init__(
        self,
        base_url: str,
        get_token: "Callable[[], str | None]",
        get_session: "Callable[[], Coroutine[Any, Any, aiohttp.ClientSession]]",
        login: "Callable[[], Coroutine[Any, Any, str]]",
    ) -> None:
        """
        Initialize Library API client.

        Args:
            base_url: Base URL of the Audiobookshelf server.
            get_token: Callback to get current auth token.
            get_session: Async callback to get HTTP session.
            login: Async callback to perform login if needed.
        """
        self.base_url = base_url
        self._get_token = get_token
        self._get_session = get_session
        self._login = login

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
        token = self._get_token()
        if not token:
            raise AudiobookshelfError("Not authenticated")

        session = await self._get_session()

        try:
            headers = {"Authorization": f"Bearer {token}"}
            async with session.get(
                f"{self.base_url}/api/items/{library_item_id}",
                headers=headers,
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    return parse_library_metadata(data, self.base_url)
                if response.status == 401:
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
            AuthenticationError: If token is expired or invalid.
        """
        token = self._get_token()
        if not token:
            token = await self._login()

        session = await self._get_session()
        headers = {"Authorization": f"Bearer {token}"}
        cover_url = f"{self.base_url}/api/items/{library_item_id}/cover"

        try:
            async with session.get(cover_url, headers=headers) as response:
                if response.status == 404:
                    return None
                if response.status == 401:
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

    async def get_library_items(self, library_id: str | None = None) -> list[dict]:
        """
        Get all library items (books) from Audiobookshelf.

        Args:
            library_id: Optional library ID filter (currently unused)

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
        token = self._get_token()
        if not token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_session()

        try:
            # GET /api/libraries/{library_id}/items or /api/items
            url = f"{self.base_url}/api/items"
            headers = {"Authorization": f"Bearer {token}"}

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
        token = self._get_token()
        if not token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_session()
        headers = {"Authorization": f"Bearer {token}"}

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
        token = self._get_token()
        if not token:
            raise AuthenticationError("Not authenticated")

        session = await self._get_session()
        headers = {"Authorization": f"Bearer {token}"}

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

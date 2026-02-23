"""Audiobookshelf metadata parsing utilities."""

import logging
from typing import Any

from src.audiobookshelf.models import LibraryMetadata

logger = logging.getLogger(__name__)


def build_abs_cover_url(
    base_url: str, item_id: str, cover_path: str | None
) -> str | None:
    """
    Build an absolute Audiobookshelf cover URL when possible.

    Args:
        base_url: Base URL of the Audiobookshelf server.
        item_id: Library item ID.
        cover_path: Cover path from metadata (may be relative or absolute).

    Returns:
        Absolute cover URL or None if not available.
    """
    if cover_path and isinstance(cover_path, str):
        if cover_path.startswith(("http://", "https://")):
            return cover_path
        normalized = cover_path if cover_path.startswith("/") else f"/{cover_path}"
        return f"{base_url}{normalized}"

    if item_id:
        return f"{base_url}/api/items/{item_id}/cover"

    return None


def parse_library_metadata(data: dict[str, Any], base_url: str) -> LibraryMetadata:
    """
    Parse raw API response into LibraryMetadata model.

    Args:
        data: Raw library item data from API.
        base_url: Base URL of the Audiobookshelf server.

    Returns:
        Parsed and validated LibraryMetadata.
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
    cover_url = build_abs_cover_url(base_url, item_id, cover_path)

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

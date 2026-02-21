"""External ISBN lookup utilities for metadata fetching.

Provides functions to fetch book metadata from external APIs (OpenLibrary, Google Books)
for fallback when Audiobookshelf metadata is incomplete or missing.
"""

import asyncio
import logging

import aiohttp

from src.audiobookshelf.models import LibraryMetadata

logger = logging.getLogger(__name__)


async def lookup_isbn_openlibrary(isbn: str) -> LibraryMetadata | None:
    """
    Fetch metadata from OpenLibrary API.

    Rate limit: ~100 req/5min (be conservative with 2s delays between calls)

    Args:
        isbn: ISBN-10 or ISBN-13

    Returns:
        LibraryMetadata or None if not found

    Example:
        >>> metadata = await lookup_isbn_openlibrary("9780441013593")
        >>> if metadata:
        ...     print(f"Found: {metadata.title} by {metadata.author}")
    """
    url = f"https://openlibrary.org/isbn/{isbn}.json"

    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response,
        ):
            if response.status == 200:
                data = await response.json()

                # Extract metadata
                title = data.get("title")
                authors = data.get("authors", [])
                author_name = None

                # Fetch author name from author key
                if authors and isinstance(authors, list) and len(authors) > 0:
                    author_ref = authors[0]
                    if isinstance(author_ref, dict) and "key" in author_ref:
                        author_key = author_ref["key"]
                        try:
                            async with session.get(
                                f"https://openlibrary.org{author_key}.json",
                                timeout=aiohttp.ClientTimeout(total=10),
                            ) as author_resp:
                                if author_resp.status == 200:
                                    author_data = await author_resp.json()
                                    author_name = author_data.get("name")
                        except Exception as e:
                            logger.debug(
                                f"Failed to fetch author details for {author_key}: {e}"
                            )

                if title and author_name:
                    # OpenLibrary doesn't have a unique item ID we can use,
                    # so we'll use the ISBN as the ID
                    return LibraryMetadata(
                        id=f"ol_{isbn}",
                        title=title,
                        author=author_name,
                        isbn=isbn,
                        description=(
                            data.get("description")
                            if isinstance(data.get("description"), str)
                            else None
                        ),
                        publisher=(
                            data.get("publishers", [None])[0]
                            if data.get("publishers")
                            else None
                        ),
                        published_year=data.get("publish_date"),
                    )
                logger.debug(
                    f"Incomplete metadata from OpenLibrary for ISBN {isbn}: "
                    f"title={title}, author={author_name}"
                )

            elif response.status == 404:
                logger.debug(f"ISBN {isbn} not found in OpenLibrary")
            else:
                logger.warning(
                    f"OpenLibrary API error {response.status} for ISBN {isbn}"
                )

    except TimeoutError:
        logger.warning(f"OpenLibrary API timeout for ISBN {isbn}")
    except Exception as e:
        logger.error(f"OpenLibrary lookup failed for ISBN {isbn}: {e}")

    return None


async def lookup_isbn_google_books(isbn: str) -> LibraryMetadata | None:
    """
    Fetch metadata from Google Books API.

    Rate limit: 1000 req/day for free tier (be conservative)

    Args:
        isbn: ISBN-10 or ISBN-13

    Returns:
        LibraryMetadata or None if not found

    Example:
        >>> metadata = await lookup_isbn_google_books("9780441013593")
        >>> if metadata:
        ...     print(f"Found: {metadata.title} by {metadata.author}")
    """
    url = f"https://www.googleapis.com/books/v1/volumes?q=isbn:{isbn}"

    try:
        async with (
            aiohttp.ClientSession() as session,
            session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as response,
        ):
            if response.status == 200:
                data = await response.json()
                items = data.get("items", [])

                if items and len(items) > 0:
                    volume_info = items[0].get("volumeInfo", {})
                    title = volume_info.get("title")
                    authors = volume_info.get("authors", [])

                    if title and authors:
                        # Google Books uses volume ID as unique identifier
                        google_id = items[0].get("id", f"gb_{isbn}")

                        # Extract publication year from publishedDate (YYYY-MM-DD or YYYY)
                        published_date = volume_info.get("publishedDate", "")
                        published_year = (
                            published_date.split("-")[0] if published_date else None
                        )

                        return LibraryMetadata(
                            id=google_id,
                            title=title,
                            author=", ".join(authors),
                            isbn=isbn,
                            description=volume_info.get("description"),
                            subtitle=volume_info.get("subtitle"),
                            publisher=volume_info.get("publisher"),
                            published_year=published_year,
                        )
                    logger.debug(
                        f"Incomplete metadata from Google Books for ISBN {isbn}: "
                        f"title={title}, authors={authors}"
                    )
                else:
                    logger.debug(f"ISBN {isbn} not found in Google Books")

            elif response.status == 429:
                logger.warning("Google Books API rate limit exceeded")
            else:
                logger.warning(
                    f"Google Books API error {response.status} for ISBN {isbn}"
                )

    except TimeoutError:
        logger.warning(f"Google Books API timeout for ISBN {isbn}")
    except Exception as e:
        logger.error(f"Google Books lookup failed for ISBN {isbn}: {e}")

    return None


async def lookup_isbn_with_fallback(isbn: str) -> LibraryMetadata | None:
    """
    Attempt to fetch metadata from multiple sources with fallback.

    Tries OpenLibrary first, then Google Books if OpenLibrary fails.
    Includes 2-second delays between API calls to respect rate limits.

    Args:
        isbn: ISBN-10 or ISBN-13

    Returns:
        LibraryMetadata from first successful lookup, or None if all fail

    Example:
        >>> metadata = await lookup_isbn_with_fallback("9780441013593")
        >>> if metadata:
        ...     print(f"Found: {metadata.title} by {metadata.author}")
    """
    # Try OpenLibrary first (more open, better for indie books)
    logger.info(f"Looking up ISBN {isbn} in OpenLibrary...")
    metadata = await lookup_isbn_openlibrary(isbn)
    if metadata:
        logger.info(f"Found metadata in OpenLibrary: {metadata.title}")
        return metadata

    # Wait 2 seconds before next API call
    logger.debug("Waiting 2s before Google Books lookup...")
    await asyncio.sleep(2)

    # Try Google Books as fallback
    logger.info(f"Looking up ISBN {isbn} in Google Books...")
    metadata = await lookup_isbn_google_books(isbn)
    if metadata:
        logger.info(f"Found metadata in Google Books: {metadata.title}")
        return metadata

    logger.warning(f"ISBN {isbn} not found in any external source")
    return None

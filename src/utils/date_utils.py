"""
Date conversion utilities for sync operations.

Provides functions to convert between different timestamp formats
used by Audiobookshelf and BookWyrm.
"""

import os
from datetime import UTC, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _get_sync_timezone() -> timezone | ZoneInfo:
    tz_name = os.getenv("SYNC_TIMEZONE") or os.getenv("TZ")

    if not tz_name:
        return UTC

    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return UTC


def timestamp_ms_to_date(timestamp_ms: int | None) -> str | None:
    """
    Convert millisecond timestamp to YYYY-MM-DD date string.

    Audiobookshelf stores dates as milliseconds since epoch (e.g., 1668120083771).
    BookWyrm expects dates as YYYY-MM-DD strings (e.g., "2026-02-10").

    Args:
        timestamp_ms: Timestamp in milliseconds since epoch (Unix time * 1000).
                     None if date is not available.

    Returns:
        Date string in YYYY-MM-DD format, or None if timestamp is None or invalid.

    Examples:
        >>> timestamp_ms_to_date(1668120083771)
        '2022-11-10'

        >>> timestamp_ms_to_date(None)
        None

        >>> timestamp_ms_to_date(0)
        None
    """
    if timestamp_ms is None or timestamp_ms <= 0:
        return None

    try:
        timestamp_seconds = timestamp_ms / 1000.0
        utc_dt = datetime.fromtimestamp(timestamp_seconds, tz=UTC)
        local_dt = utc_dt.astimezone(_get_sync_timezone())
        return local_dt.strftime("%Y-%m-%d")
    except (ValueError, OSError):
        # Invalid timestamp (e.g., year out of range)
        return None

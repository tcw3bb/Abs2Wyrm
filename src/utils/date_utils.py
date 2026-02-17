"""
Date conversion utilities for sync operations.

Provides functions to convert between different timestamp formats
used by Audiobookshelf and BookWyrm.
"""

from datetime import datetime
from typing import Optional


def timestamp_ms_to_date(timestamp_ms: Optional[int]) -> Optional[str]:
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
        # Convert milliseconds to seconds for datetime
        timestamp_seconds = timestamp_ms / 1000.0
        dt = datetime.fromtimestamp(timestamp_seconds)
        return dt.strftime("%Y-%m-%d")
    except (ValueError, OSError) as e:
        # Invalid timestamp (e.g., year out of range)
        return None

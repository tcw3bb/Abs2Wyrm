"""Utility functions for time formatting and date helpers."""

from __future__ import annotations

from datetime import UTC, date, timedelta


def format_duration(seconds: int) -> str:
    """Format seconds into human-readable string like '847 hours 23 minutes'."""
    if seconds <= 0:
        return "0 minutes"
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    if hours > 0 and minutes > 0:
        return f"{hours:,} hours {minutes} minutes"
    if hours > 0:
        return f"{hours:,} hours"
    return f"{minutes} minutes"


def format_hours(seconds: int) -> str:
    """Format seconds into compact hours string like '847h'."""
    hours = seconds / 3600
    if hours >= 1:
        return f"{hours:.1f}h"
    minutes = seconds // 60
    return f"{minutes}m"


def ms_to_seconds(ms: int | None) -> int:
    """Convert milliseconds to seconds."""
    if not ms:
        return 0
    return ms // 1000


def date_from_timestamp(ts: int | float) -> date:
    """Convert Unix timestamp (seconds) to date."""
    from datetime import datetime

    return datetime.fromtimestamp(ts, tz=UTC).date()


def dates_in_range(start: date, end: date) -> list[date]:
    """Return all dates from start to end inclusive."""
    result = []
    current = start
    while current <= end:
        result.append(current)
        current += timedelta(days=1)
    return result

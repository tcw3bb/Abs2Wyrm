"""Library totals, books added in period, backlog estimation."""

from __future__ import annotations

from datetime import UTC, date, timedelta

from abs_stats.models import LibraryStats
from abs_stats.utils import ms_to_seconds


def calculate_library_totals(library_stats: dict) -> tuple[int, int, int]:
    """
    Return (total_items, total_duration_seconds, total_size_bytes).
    """
    total_items = library_stats.get("totalItems", 0)
    total_duration_ms = library_stats.get("totalDuration", 0)
    total_size = library_stats.get("totalSize", 0)
    return total_items, ms_to_seconds(int(total_duration_ms * 1000)), total_size


def calculate_books_added(items: list[dict], period_start: date) -> tuple[int, int]:
    """
    Count items added since period_start.

    Returns:
        (count_added, duration_added_seconds)
    """
    from datetime import datetime

    period_ts = (
        int(
            datetime(
                period_start.year, period_start.month, period_start.day, tzinfo=UTC
            ).timestamp()
        )
        * 1000
    )  # ms timestamp
    count = 0
    duration_ms = 0
    for item in items:
        added_at = item.get("addedAt", 0)
        if added_at >= period_ts:
            count += 1
            media = item.get("media", {})
            dur = media.get("duration", 0) or 0
            duration_ms += dur * 1000  # duration is in seconds in ABS
    return count, ms_to_seconds(int(duration_ms))


def calculate_backlog(total_duration_seconds: int, listened_seconds: int) -> int:
    """Calculate remaining unlistened seconds."""
    return max(0, total_duration_seconds - listened_seconds)


def estimate_clear_date(backlog_seconds: int, avg_daily_seconds: int) -> date | None:
    """
    Estimate when backlog will be cleared at current daily pace.

    Returns None if avg_daily_seconds is 0 or unrealistic.
    """
    if avg_daily_seconds <= 0 or backlog_seconds <= 0:
        return None
    days_needed = backlog_seconds / avg_daily_seconds
    if days_needed > 365 * 50:  # more than 50 years, skip
        return None
    return date.today() + timedelta(days=int(days_needed))


def build_library_stats(
    all_library_data: list[dict],
    listening_total_seconds: int,
    period_start: date,
    period_days: int,
) -> LibraryStats:
    """Build LibraryStats from all library data combined."""
    total_items = 0
    total_duration_seconds = 0
    total_size_bytes = 0
    items_added = 0
    duration_added = 0

    for lib_data in all_library_data:
        lib_stats = lib_data.get("stats", {})
        items = lib_data.get("items", [])

        items_count, dur_s, size = calculate_library_totals(lib_stats)
        total_items += items_count
        total_duration_seconds += dur_s
        total_size_bytes += size

        added_count, added_dur = calculate_books_added(items, period_start)
        items_added += added_count
        duration_added += added_dur

    backlog = calculate_backlog(total_duration_seconds, listening_total_seconds)
    percent_listened = (
        round(listening_total_seconds / total_duration_seconds * 100, 1)
        if total_duration_seconds > 0
        else 0.0
    )

    avg_daily = listening_total_seconds // period_days if period_days > 0 else 0
    clear_date = estimate_clear_date(backlog, avg_daily)

    return LibraryStats(
        total_items=total_items,
        total_duration_seconds=total_duration_seconds,
        total_size_bytes=total_size_bytes,
        items_added_in_period=items_added,
        duration_added_in_period=duration_added,
        percent_listened=percent_listened,
        backlog_seconds=backlog,
        estimated_clear_date=clear_date,
    )

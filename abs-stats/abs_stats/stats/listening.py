"""Listening time, streaks, peak hours, and device breakdown."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime

from abs_stats.models import ListeningStats
from abs_stats.utils import dates_in_range, format_duration


def calculate_total_time(listening_stats: dict) -> tuple[int, str]:
    """Return (total_seconds, formatted_string) from API listening-stats response."""
    # totalTime comes back in seconds (float) from ABS, not ms
    total_s = int(listening_stats.get("totalTime") or 0)
    return total_s, format_duration(total_s)


def calculate_streaks(
    days_dict: dict[str, float], period_start: date
) -> tuple[int, int, str | None, str | None]:
    """
    Calculate current and longest listening streaks.

    Args:
        days_dict: mapping of "YYYY-MM-DD" -> seconds listened (may be float)
        period_start: start of the analysis period

    Returns:
        (current_streak, longest_streak, longest_start_str, longest_end_str)
    """
    today = date.today()
    all_dates = dates_in_range(period_start, today)

    current = 0
    longest = 0
    longest_start: date | None = None
    longest_end: date | None = None

    for d in reversed(all_dates):
        if (days_dict.get(d.isoformat()) or 0) > 0:
            current += 1
        else:
            break

    run_len = 0
    run_start_candidate: date | None = None
    for d in all_dates:
        if (days_dict.get(d.isoformat()) or 0) > 0:
            if run_len == 0:
                run_start_candidate = d
            run_len += 1
            if run_len > longest:
                longest = run_len
                longest_start = run_start_candidate
                longest_end = d
        else:
            run_len = 0
            run_start_candidate = None

    start_str = longest_start.strftime("%b %d") if longest_start else None
    end_str = longest_end.strftime("%b %d") if longest_end else None
    return current, longest, start_str, end_str


def calculate_peak_hour(sessions: list[dict]) -> tuple[int, str]:
    """
    Find peak listening hour from session list.
    startedAt is ms; timeListening is seconds (float).

    Returns:
        (peak_hour_0_to_23, label)
    """
    hour_buckets: dict[int, float] = defaultdict(float)
    for session in sessions:
        started_at = session.get("startedAt") or 0
        if not started_at:
            continue
        dt = datetime.fromtimestamp(started_at / 1000, tz=UTC)
        duration = session.get("timeListening") or 0
        hour_buckets[dt.hour] += duration

    if not hour_buckets:
        return 12, "Daytime"

    peak = max(hour_buckets, key=lambda h: hour_buckets[h])
    return peak, _hour_label(peak)


def _hour_label(hour: int) -> str:
    if 5 <= hour < 9:
        return "Early Bird"
    if 9 <= hour < 17:
        return "Daytime"
    if 17 <= hour < 21:
        return "Evening"
    return "Night Owl"


def calculate_day_of_week(listening_stats: dict) -> dict[str, int]:
    """
    Return listening seconds by day of week.
    Uses the pre-aggregated dayOfWeek field from the API when available.
    """
    day_of_week = listening_stats.get("dayOfWeek")
    all_days = [
        "Sunday",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
    ]

    if isinstance(day_of_week, dict):
        return {day: int(day_of_week.get(day) or 0) for day in all_days}

    # Fallback: compute from raw days dict
    days_map = {
        0: "Sunday",
        1: "Monday",
        2: "Tuesday",
        3: "Wednesday",
        4: "Thursday",
        5: "Friday",
        6: "Saturday",
    }
    result: dict[str, int] = dict.fromkeys(all_days, 0)
    for date_str, seconds in (listening_stats.get("days") or {}).items():
        try:
            d = date.fromisoformat(date_str)
            result[days_map[d.isoweekday() % 7]] += int(seconds or 0)
        except (ValueError, KeyError):
            continue
    return result


def calculate_device_breakdown(sessions: list[dict]) -> dict[str, int]:
    """
    Aggregate listening seconds by device/client name.
    timeListening in sessions is in seconds (float).
    """
    device_seconds: dict[str, float] = defaultdict(float)
    for session in sessions:
        device = session.get("deviceInfo") or {}
        client_name = device.get("clientName") or "Unknown"
        duration = session.get("timeListening") or 0
        device_seconds[client_name] += duration
    return {k: int(v) for k, v in device_seconds.items()}


def calculate_today_seconds(listening_stats: dict) -> int:
    """Get seconds listened today — uses the pre-computed 'today' field."""
    return int(listening_stats.get("today") or 0)


def build_listening_stats(
    listening_stats: dict,
    sessions: list[dict],
    period_start: date,
) -> ListeningStats:
    """Build the full ListeningStats model."""
    total_seconds, total_formatted = calculate_total_time(listening_stats)
    days_dict = listening_stats.get("days") or {}
    current_streak, longest_streak, longest_start, longest_end = calculate_streaks(
        days_dict, period_start
    )
    peak_hour, peak_hour_label = calculate_peak_hour(sessions)
    by_day_of_week = calculate_day_of_week(listening_stats)
    by_device = calculate_device_breakdown(sessions)
    today_seconds = calculate_today_seconds(listening_stats)

    return ListeningStats(
        total_seconds=total_seconds,
        total_formatted=total_formatted,
        days_equivalent=round(total_seconds / 86400, 1),
        streak_current=current_streak,
        streak_longest=longest_streak,
        streak_longest_start=longest_start,
        streak_longest_end=longest_end,
        peak_hour=peak_hour,
        peak_hour_label=peak_hour_label,
        by_day_of_week=by_day_of_week,
        by_device=by_device,
        today_seconds=today_seconds,
    )

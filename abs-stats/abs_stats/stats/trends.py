"""Monthly trends and listening patterns."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from abs_stats.models import TrendStats


def calculate_monthly_breakdown(
    days_dict: dict[str, int], period_start: date
) -> dict[str, int]:
    """
    Aggregate listening seconds by month (YYYY-MM).

    Args:
        days_dict: {"YYYY-MM-DD": seconds, ...}
        period_start: start of analysis period
    """
    monthly: dict[str, int] = defaultdict(int)
    for date_str, seconds in days_dict.items():
        try:
            d = date.fromisoformat(date_str)
            if d >= period_start:
                month_key = d.strftime("%Y-%m")
                monthly[month_key] += int(seconds or 0)
        except ValueError:
            continue
    return dict(monthly)


def build_trend_stats(listening_stats: dict, period_start: date) -> TrendStats:
    """Build TrendStats model."""
    days_dict = listening_stats.get("days", {})
    by_month = calculate_monthly_breakdown(days_dict, period_start)

    biggest_month: str | None = None
    biggest_month_seconds = 0
    if by_month:
        biggest_month = max(by_month, key=lambda k: by_month[k])
        biggest_month_seconds = by_month[biggest_month]

    return TrendStats(
        by_month=by_month,
        biggest_month=biggest_month,
        biggest_month_seconds=biggest_month_seconds,
    )

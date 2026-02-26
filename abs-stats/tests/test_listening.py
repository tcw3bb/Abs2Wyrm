"""Tests for listening stats module."""

from __future__ import annotations

from datetime import date

from abs_stats.stats.listening import (
    calculate_day_of_week,
    calculate_device_breakdown,
    calculate_peak_hour,
    calculate_streaks,
    calculate_total_time,
)
from abs_stats.utils import format_duration


def test_total_time_calculation(sample_listening_stats):
    total_s, formatted = calculate_total_time(sample_listening_stats)
    assert total_s == 3_050_280  # ms / 1000
    assert "hours" in formatted


def test_format_duration_hours_and_minutes():
    assert format_duration(3661) == "1 hours 1 minutes"
    assert format_duration(3600) == "1 hours"
    assert format_duration(60) == "1 minutes"
    assert format_duration(0) == "0 minutes"


def test_streak_calculation():
    days = {
        "2025-01-01": 3600,
        "2025-01-02": 7200,
        "2025-01-03": 5400,
        "2025-01-04": 0,
        "2025-01-05": 3600,
    }
    period_start = date(2025, 1, 1)
    current, longest, start, end = calculate_streaks(days, period_start)
    assert longest >= 3
    assert start is not None


def test_streak_empty_days():
    current, longest, start, end = calculate_streaks({}, date(2025, 1, 1))
    assert longest == 0
    assert start is None


def test_peak_hour(sample_sessions):
    peak, label = calculate_peak_hour(sample_sessions)
    assert 0 <= peak <= 23
    assert label in ("Early Bird", "Daytime", "Evening", "Night Owl")


def test_peak_hour_empty_sessions():
    peak, label = calculate_peak_hour([])
    assert peak == 12
    assert label == "Daytime"


def test_day_of_week(sample_listening_stats):
    result = calculate_day_of_week(sample_listening_stats)
    assert set(result.keys()) == {
        "Sunday",
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
    }
    assert all(isinstance(v, int) for v in result.values())


def test_device_breakdown(sample_sessions):
    devices = calculate_device_breakdown(sample_sessions)
    assert "ABS Android" in devices
    assert "ABS Web App" in devices
    assert devices["ABS Android"] > devices["ABS Web App"]

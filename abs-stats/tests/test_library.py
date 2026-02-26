"""Tests for library stats module."""

from __future__ import annotations

from datetime import date

from abs_stats.stats.library import (
    calculate_backlog,
    calculate_books_added,
    calculate_library_totals,
    estimate_clear_date,
)


def test_library_totals(sample_library_data):
    lib_stats = sample_library_data[0]["stats"]
    total_items, total_duration_s, total_size = calculate_library_totals(lib_stats)
    assert total_items == 234
    assert total_size == 500_000_000_000


def test_books_added_in_period(sample_library_data):
    items = sample_library_data[0]["items"]
    # period_start = 2025-01-01 so item-1 (added 2025-01-01) qualifies
    period_start = date(2025, 1, 1)
    count, duration = calculate_books_added(items, period_start)
    assert count == 1


def test_books_added_none_in_period(sample_library_data):
    items = sample_library_data[0]["items"]
    period_start = date(2026, 1, 1)  # future
    count, duration = calculate_books_added(items, period_start)
    assert count == 0


def test_backlog():
    assert calculate_backlog(10000, 3000) == 7000
    assert calculate_backlog(3000, 10000) == 0


def test_estimate_clear_date():
    result = estimate_clear_date(86400, 3600)  # 1 day of content, 1h/day pace
    assert result is not None
    assert result > date.today()


def test_estimate_clear_date_no_pace():
    assert estimate_clear_date(86400, 0) is None


def test_estimate_clear_date_zero_backlog():
    assert estimate_clear_date(0, 3600) is None

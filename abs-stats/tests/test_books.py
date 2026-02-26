"""Tests for book stats module."""

from __future__ import annotations

from datetime import date

import pytest
from abs_stats.stats.books import (
    calculate_book_counts,
    calculate_completion_rate,
    find_fastest_slowest,
)

# Fixtures use 2025-01-01 timestamps; cover the full year
PERIOD_START = date(2025, 1, 1)
PERIOD_END = date(2025, 12, 31)


def test_book_counts(sample_media_progress):
    finished, in_progress, not_started = calculate_book_counts(
        sample_media_progress, PERIOD_START, PERIOD_END
    )
    assert finished == 2
    assert in_progress == 1
    assert not_started == 1


def test_book_counts_excludes_outside_period(sample_media_progress):
    # Use a period that excludes both finished books (both finish in early 2025)
    past_start = date(2024, 1, 1)
    past_end = date(2024, 12, 31)
    finished, in_progress, not_started = calculate_book_counts(
        sample_media_progress, past_start, past_end
    )
    assert finished == 0
    assert in_progress == 1
    assert not_started == 1


def test_completion_rate():
    assert calculate_completion_rate(8, 10) == 80.0
    assert calculate_completion_rate(0, 0) == 0.0
    assert calculate_completion_rate(1, 3) == pytest.approx(33.3, rel=0.01)


def test_fastest_slowest(sample_media_progress, sample_items_cache):
    fastest, slowest, avg = find_fastest_slowest(
        sample_media_progress, sample_items_cache, PERIOD_START, PERIOD_END
    )
    assert fastest is not None
    assert slowest is not None
    assert fastest.days_to_finish <= slowest.days_to_finish
    # item-1 = 3 days, item-2 = 47 days
    assert fastest.days_to_finish == pytest.approx(3.0, rel=0.01)
    assert slowest.days_to_finish == pytest.approx(47.0, rel=0.01)
    assert avg == pytest.approx(25.0, rel=0.01)


def test_fastest_slowest_no_finished(sample_items_cache):
    progress = [{"libraryItemId": "item-1", "isFinished": False, "currentTime": 100}]
    fastest, slowest, avg = find_fastest_slowest(
        progress, sample_items_cache, PERIOD_START, PERIOD_END
    )
    assert fastest is None
    assert slowest is None
    assert avg == 0.0


def test_fastest_slowest_excludes_outside_period(
    sample_media_progress, sample_items_cache
):
    # Period before both finished books
    fastest, slowest, avg = find_fastest_slowest(
        sample_media_progress, sample_items_cache, date(2024, 1, 1), date(2024, 12, 31)
    )
    assert fastest is None
    assert slowest is None
    assert avg == 0.0

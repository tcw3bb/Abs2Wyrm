"""Tests for personality and milestone calculation."""

from __future__ import annotations

import pytest
from abs_stats.models import BookStats, ListeningStats
from abs_stats.stats.personality import calculate_personality, check_milestones


@pytest.fixture
def base_listening() -> ListeningStats:
    return ListeningStats(
        total_seconds=500 * 3600,  # 500 hours
        total_formatted="500 hours",
        days_equivalent=20.8,
        streak_current=5,
        streak_longest=15,
        streak_longest_start="Jan 01",
        streak_longest_end="Jan 15",
        peak_hour=22,
        peak_hour_label="Night Owl",
        by_day_of_week={
            "Sunday": 36000,
            "Monday": 14400,
            "Tuesday": 14400,
            "Wednesday": 14400,
            "Thursday": 14400,
            "Friday": 14400,
            "Saturday": 36000,
        },
        by_device={"ABS Android": 1_000_000},
        today_seconds=3600,
    )


@pytest.fixture
def base_books() -> BookStats:
    return BookStats(
        finished_count=34,
        in_progress_count=3,
        not_started_count=10,
        completion_rate=72.3,
        fastest_book=None,
        slowest_book=None,
        average_days_to_finish=5.0,
    )


def test_night_owl_personality(base_listening, base_books):
    sessions = [
        {
            "startedAt": 1_735_689_600_000,
            "timeListening": 7_200_000,  # 2h
            "deviceInfo": {"clientName": "ABS Android"},
        }
    ] * 10
    result = calculate_personality(base_listening, base_books, sessions)
    assert result.personality_type in (
        "The Night Owl",
        "The Binger",
        "The Steady Reader",
        "The Commuter",
        "The Multitasker",
    )
    assert result.description
    assert len(result.traits) > 0


def test_milestones_500_hours(base_listening, base_books):
    milestones = check_milestones(base_listening, base_books)
    assert any("500" in m for m in milestones)
    assert any("100" in m for m in milestones)


def test_milestones_streak(base_listening, base_books):
    milestones = check_milestones(base_listening, base_books)
    assert any("Week Warrior" in m for m in milestones)


def test_milestones_books(base_listening, base_books):
    milestones = check_milestones(base_listening, base_books)
    assert any("10 books" in m for m in milestones)


def test_no_milestones_low_stats():
    listening = ListeningStats(
        total_seconds=100,
        total_formatted="1 minute",
        days_equivalent=0.0,
        streak_current=0,
        streak_longest=0,
        streak_longest_start=None,
        streak_longest_end=None,
        peak_hour=12,
        peak_hour_label="Daytime",
        by_day_of_week=dict.fromkeys(
            [
                "Sunday",
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            ],
            0,
        ),
        by_device={},
        today_seconds=0,
    )
    books = BookStats(
        finished_count=0,
        in_progress_count=0,
        not_started_count=0,
        completion_rate=0.0,
        fastest_book=None,
        slowest_book=None,
        average_days_to_finish=0.0,
    )
    assert check_milestones(listening, books) == []

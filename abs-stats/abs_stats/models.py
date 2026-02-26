"""Pydantic models for ABS Stats data."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class BookInfo(BaseModel):
    item_id: str
    title: str
    author: str
    days_to_finish: float
    duration_seconds: int


class AuthorStat(BaseModel):
    name: str
    seconds_listened: int
    book_count: int


class GenreStat(BaseModel):
    name: str
    book_count: int
    percent: float


class NarratorStat(BaseModel):
    name: str
    seconds_listened: int


class SeriesStat(BaseModel):
    name: str
    total_books: int
    finished_books: int
    completion_percent: float


class ListeningStats(BaseModel):
    total_seconds: int
    total_formatted: str
    days_equivalent: float
    streak_current: int
    streak_longest: int
    streak_longest_start: str | None
    streak_longest_end: str | None
    peak_hour: int
    peak_hour_label: str
    by_day_of_week: dict[str, int]
    by_device: dict[str, int]
    today_seconds: int


class BookStats(BaseModel):
    finished_count: int
    in_progress_count: int
    not_started_count: int
    completion_rate: float
    fastest_book: BookInfo | None
    slowest_book: BookInfo | None
    average_days_to_finish: float


class LibraryStats(BaseModel):
    total_items: int
    total_duration_seconds: int
    total_size_bytes: int
    items_added_in_period: int
    duration_added_in_period: int
    percent_listened: float
    backlog_seconds: int
    estimated_clear_date: date | None


class ContentStats(BaseModel):
    top_authors: list[AuthorStat]
    top_genres: list[GenreStat]
    top_narrators: list[NarratorStat]
    series_progress: list[SeriesStat]


class TrendStats(BaseModel):
    by_month: dict[str, int]
    biggest_month: str | None
    biggest_month_seconds: int


class PersonalityResult(BaseModel):
    personality_type: str
    description: str
    traits: list[str]


class FullReport(BaseModel):
    period_start: date
    period_end: date
    period_label: str
    listening: ListeningStats
    books: BookStats
    library: LibraryStats
    content: ContentStats
    trends: TrendStats
    personality: PersonalityResult
    milestones: list[str]

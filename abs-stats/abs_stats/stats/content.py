"""Author, genre, narrator, and series stats."""

from __future__ import annotations

from collections import defaultdict

from abs_stats.models import (
    AuthorStat,
    ContentStats,
    GenreStat,
    NarratorStat,
    SeriesStat,
)


def calculate_top_authors(listening_stats: dict) -> list[AuthorStat]:
    """
    Build top authors by listening time.

    listening_stats["items"] is a dict keyed by item_id.
    Each value has timeListening (seconds) and mediaMetadata.authors (list of {name}).
    """
    author_seconds: dict[str, float] = defaultdict(float)
    author_books: dict[str, set] = defaultdict(set)

    items = listening_stats.get("items") or {}
    # items is either a dict or a list depending on ABS version — handle both
    entries = items.values() if isinstance(items, dict) else items

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        item_id = entry.get("id", "")
        time_s = entry.get("timeListening") or 0
        meta = entry.get("mediaMetadata") or {}
        authors = meta.get("authors") or []
        for author in authors:
            name = author.get("name") if isinstance(author, dict) else str(author)
            if name:
                author_seconds[name] += time_s
                author_books[name].add(item_id)

    sorted_authors = sorted(author_seconds.items(), key=lambda x: x[1], reverse=True)
    return [
        AuthorStat(
            name=name,
            seconds_listened=int(secs),
            book_count=len(author_books[name]),
        )
        for name, secs in sorted_authors[:10]
    ]


def calculate_top_genres(library_stats_list: list[dict]) -> list[GenreStat]:
    """Build genre distribution from library stats."""
    genre_counts: dict[str, int] = defaultdict(int)

    for lib_stats in library_stats_list:
        genres = lib_stats.get("genres") or []
        for g in genres:
            name = g.get("genre", "Unknown")
            count = g.get("count", 0)
            genre_counts[name] += count

    total = sum(genre_counts.values())
    sorted_genres = sorted(genre_counts.items(), key=lambda x: x[1], reverse=True)

    return [
        GenreStat(
            name=name,
            book_count=count,
            percent=round(count / total * 100, 1) if total > 0 else 0.0,
        )
        for name, count in sorted_genres[:10]
    ]


def calculate_top_narrators(sessions: list[dict]) -> list[NarratorStat]:
    """
    Aggregate listening time per narrator from sessions.
    Sessions have mediaMetadata.narrators (list of strings) and timeListening (seconds).
    """
    narrator_seconds: dict[str, float] = defaultdict(float)

    for session in sessions:
        duration = session.get("timeListening") or 0
        meta = session.get("mediaMetadata") or {}
        narrators = meta.get("narrators") or []
        if not narrators:
            continue
        per_narrator = duration / len(narrators)
        for narrator in narrators:
            if narrator:
                narrator_seconds[narrator] += per_narrator

    sorted_narrators = sorted(
        narrator_seconds.items(), key=lambda x: x[1], reverse=True
    )
    return [
        NarratorStat(name=name, seconds_listened=int(secs))
        for name, secs in sorted_narrators[:10]
    ]


def calculate_series_progress(
    media_progress: list[dict],
    sessions: list[dict],
) -> list[SeriesStat]:
    """
    Calculate completion percentage per series.
    Uses sessions for series metadata (mediaMetadata.series) and
    media_progress for finished status (keyed by libraryItemId).
    """
    finished_ids = {p["libraryItemId"] for p in media_progress if p.get("isFinished")}

    series_items: dict[str, set] = defaultdict(set)
    series_finished: dict[str, set] = defaultdict(set)

    for session in sessions:
        item_id = session.get("libraryItemId", "")
        meta = session.get("mediaMetadata") or {}
        series_list = meta.get("series") or []
        for series in series_list:
            name = series.get("name", "") if isinstance(series, dict) else str(series)
            if name:
                series_items[name].add(item_id)
                if item_id in finished_ids:
                    series_finished[name].add(item_id)

    result = []
    for series_name, items in series_items.items():
        total = len(items)
        finished = len(series_finished.get(series_name, set()))
        result.append(
            SeriesStat(
                name=series_name,
                total_books=total,
                finished_books=finished,
                completion_percent=(
                    round(finished / total * 100, 1) if total > 0 else 0.0
                ),
            )
        )
    result.sort(key=lambda s: s.completion_percent, reverse=True)
    return result[:10]


def build_content_stats(
    listening_stats: dict,
    sessions: list[dict],
    media_progress: list[dict],
    all_library_data: list[dict],
) -> ContentStats:
    """Build ContentStats model."""
    lib_stats_list = [ld.get("stats", {}) for ld in all_library_data]

    return ContentStats(
        top_authors=calculate_top_authors(listening_stats),
        top_genres=calculate_top_genres(lib_stats_list),
        top_narrators=calculate_top_narrators(sessions),
        series_progress=calculate_series_progress(media_progress, sessions),
    )

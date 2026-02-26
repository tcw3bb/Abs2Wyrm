"""Book progress stats: finished, in-progress, fastest/slowest."""

from __future__ import annotations

from datetime import UTC, date, datetime

from abs_stats.models import BookInfo, BookStats


def _period_ms(period_start: date, period_end: date) -> tuple[int, int]:
    """Convert date range to millisecond timestamps (inclusive of end day)."""
    start_ms = (
        int(
            datetime(
                period_start.year, period_start.month, period_start.day, tzinfo=UTC
            ).timestamp()
        )
        * 1000
    )
    end_ms = (
        int(
            datetime(
                period_end.year, period_end.month, period_end.day, tzinfo=UTC
            ).timestamp()
        )
        * 1000
        + 86_400_000
    )
    return start_ms, end_ms


def calculate_book_counts(
    media_progress: list[dict],
    period_start: date,
    period_end: date,
) -> tuple[int, int, int]:
    """
    Parse mediaProgress array, filtering finished books by period.

    Returns:
        (finished_count, in_progress_count, not_started_count)
    """
    period_start_ms, period_end_ms = _period_ms(period_start, period_end)
    finished = 0
    in_progress = 0
    not_started = 0
    for prog in media_progress:
        if prog.get("isFinished"):
            finished_at = prog.get("finishedAt")
            if finished_at and period_start_ms <= finished_at <= period_end_ms:
                finished += 1
        elif prog.get("currentTime", 0) > 0:
            in_progress += 1
        else:
            not_started += 1
    return finished, in_progress, not_started


def calculate_completion_rate(finished: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round(finished / total * 100, 1)


def find_fastest_slowest(
    media_progress: list[dict],
    items_cache: dict[str, dict],
    period_start: date,
    period_end: date,
) -> tuple[BookInfo | None, BookInfo | None, float]:
    """
    Find fastest and slowest finished books within the period.

    Args:
        media_progress: list from /api/me
        items_cache: mapping of item_id -> item metadata
        period_start: start of reporting period
        period_end: end of reporting period

    Returns:
        (fastest, slowest, average_days)
    """
    period_start_ms, period_end_ms = _period_ms(period_start, period_end)
    finished_books: list[tuple[float, str, dict, dict]] = []

    for prog in media_progress:
        if not prog.get("isFinished"):
            continue
        started = prog.get("startedAt")
        finished_at = prog.get("finishedAt")
        if not started or not finished_at:
            continue
        if not (period_start_ms <= finished_at <= period_end_ms):
            continue
        days = (finished_at - started) / 86400000  # ms -> days
        if days < 0:
            continue
        item_id = prog.get("libraryItemId", "")
        item = items_cache.get(item_id, {})
        finished_books.append((days, item_id, item, prog))

    if not finished_books:
        return None, None, 0.0

    finished_books.sort(key=lambda x: x[0])
    avg_days = round(sum(d for d, *_ in finished_books) / len(finished_books), 1)

    def make_book_info(days: float, item_id: str, item: dict, prog: dict) -> BookInfo:
        media = item.get("media", {})
        meta = media.get("metadata", {})
        title = meta.get("title") or prog.get("displayTitle") or "Unknown"
        author = meta.get("authorName") or prog.get("displayAuthor") or "Unknown"
        duration = int(media.get("duration") or 0)
        return BookInfo(
            item_id=item_id,
            title=title,
            author=author,
            days_to_finish=round(days, 1),
            duration_seconds=duration,
        )

    fastest = make_book_info(*finished_books[0])
    slowest = make_book_info(*finished_books[-1])
    return fastest, slowest, avg_days


def build_book_stats(
    media_progress: list[dict],
    items_cache: dict[str, dict],
    period_start: date,
    period_end: date,
) -> BookStats:
    """Build BookStats model."""
    finished, in_progress, not_started = calculate_book_counts(
        media_progress, period_start, period_end
    )
    total = finished + in_progress + not_started
    completion_rate = calculate_completion_rate(finished, total)
    fastest, slowest, avg_days = find_fastest_slowest(
        media_progress, items_cache, period_start, period_end
    )

    return BookStats(
        finished_count=finished,
        in_progress_count=in_progress,
        not_started_count=not_started,
        completion_rate=completion_rate,
        fastest_book=fastest,
        slowest_book=slowest,
        average_days_to_finish=avg_days,
    )

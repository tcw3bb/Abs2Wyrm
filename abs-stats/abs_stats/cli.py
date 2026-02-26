"""CLI entry point for abs-stats."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta

import click

from abs_stats.client import ABSClient
from abs_stats.formatters.json_export import export_to_json
from abs_stats.formatters.rich_output import console, print_report
from abs_stats.models import FullReport
from abs_stats.stats.books import build_book_stats
from abs_stats.stats.content import build_content_stats
from abs_stats.stats.library import build_library_stats
from abs_stats.stats.listening import build_listening_stats
from abs_stats.stats.personality import calculate_personality, check_milestones
from abs_stats.stats.trends import build_trend_stats


def _period_label(months: int, days: int | None, year: int | None) -> str:
    if year:
        return f"Full Year {year}"
    if days:
        return f"Last {days} Days"
    if months == 12:
        return "Last 12 Months"
    return f"Last {months} Months"


async def run_stats(
    url: str,
    token: str,
    months: int,
    days: int | None,
    year: int | None,
    json_path: str | None,
) -> None:
    if year:
        period_start = date(year, 1, 1)
        period_end = date(year, 12, 31)
        period_days = 365
    else:
        period_end = date.today()
        if days:
            period_start = period_end - timedelta(days=days)
            period_days = days
        else:
            period_start = period_end - timedelta(days=months * 30)
            period_days = months * 30

    console.print(f"[dim]Fetching data from {url} ...[/dim]")

    client = ABSClient(base_url=url, token=token)
    try:
        data = await client.fetch_all_data()
    except Exception as exc:
        console.print(f"[bold red]Error fetching data:[/bold red] {exc}")
        raise SystemExit(1) from exc

    me = data["me"]
    listening_stats = data["listening_stats"]
    sessions = data["sessions"]
    all_library_data = data["libraries"]

    # Build items cache from all library items
    items_cache: dict[str, dict] = {}
    for lib_data in all_library_data:
        for item in lib_data.get("items", []):
            items_cache[item["id"]] = item

    media_progress = me.get("mediaProgress", [])

    console.print("[dim]Calculating stats...[/dim]")

    listening = build_listening_stats(listening_stats, sessions, period_start)
    books = build_book_stats(media_progress, items_cache, period_start, period_end)
    library = build_library_stats(
        all_library_data, listening.total_seconds, period_start, period_days
    )
    content = build_content_stats(
        listening_stats, sessions, media_progress, all_library_data
    )
    trends = build_trend_stats(listening_stats, period_start)
    personality = calculate_personality(listening, books, sessions)
    milestones = check_milestones(listening, books)

    report = FullReport(
        period_start=period_start,
        period_end=period_end,
        period_label=_period_label(months, days, year),
        listening=listening,
        books=books,
        library=library,
        content=content,
        trends=trends,
        personality=personality,
        milestones=milestones,
    )

    if json_path:
        export_to_json(report, json_path)
        console.print(f"[green]JSON exported to:[/green] {json_path}")

    print_report(report)


@click.command()
@click.option(
    "--url",
    envvar="ABS_URL",
    required=True,
    help="Audiobookshelf server URL (or set ABS_URL env var)",
)
@click.option(
    "--token",
    envvar="ABS_TOKEN",
    required=True,
    help="API token (or set ABS_TOKEN env var)",
)
@click.option(
    "--months", default=12, show_default=True, help="Number of months to analyze"
)
@click.option(
    "--days",
    default=None,
    type=int,
    help="Number of days to analyze (overrides --months)",
)
@click.option(
    "--year",
    default=None,
    type=int,
    help="Calendar year to analyze, e.g. 2025 (overrides --days and --months)",
)
@click.option(
    "--json",
    "json_path",
    default=None,
    metavar="FILE",
    help="Export stats to JSON file",
)
def main(
    url: str,
    token: str,
    months: int,
    days: int | None,
    year: int | None,
    json_path: str | None,
) -> None:
    """Generate Audiobookshelf listening statistics (Spotify Wrapped style)."""
    asyncio.run(run_stats(url, token, months, days, year, json_path))


if __name__ == "__main__":
    main()

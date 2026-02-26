"""Rich terminal formatter for ABS stats report."""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from abs_stats.models import FullReport
from abs_stats.utils import format_duration, format_hours

console = Console()

_DEVICE_EMOJI = {
    "android": "📱",
    "ios": "📱",
    "mobile": "📱",
    "web": "💻",
    "desktop": "🖥️",
    "windows": "🖥️",
    "mac": "🖥️",
    "linux": "🖥️",
}

_DOW_ORDER = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
]


def _bar(value: int, max_value: int, width: int = 20) -> str:
    if max_value == 0:
        return ""
    filled = round(value / max_value * width)
    return "█" * filled + "░" * (width - filled)


def _device_emoji(name: str) -> str:
    lower = name.lower()
    for key, emoji in _DEVICE_EMOJI.items():
        if key in lower:
            return emoji
    return "🔊"


def print_report(report: FullReport) -> None:
    """Print the full fancy report to the terminal."""
    _print_header(report)
    _print_listening(report)
    _print_books(report)
    _print_authors(report)
    _print_narrators(report)
    _print_genres(report)
    _print_devices(report)
    _print_library(report)
    _print_trends(report)
    _print_personality(report)
    _print_milestones(report)


def _print_header(report: FullReport) -> None:
    start = report.period_start.strftime("%B %Y")
    end = report.period_end.strftime("%B %Y")
    date_range = start if start == end else f"{start} - {end}"
    content = Text(justify="center")
    content.append("📚 YOUR YEAR IN AUDIO\n", style="bold yellow")
    content.append(date_range, style="dim")
    console.print(Panel(content, box=box.ROUNDED, style="bold blue"))
    console.print()


def _print_listening(report: FullReport) -> None:
    ls = report.listening
    console.rule("[bold cyan]🎧 LISTENING TIME[/bold cyan]")
    console.print(
        f"  [bold]Total:[/bold] {ls.total_formatted}  ([dim]{ls.days_equivalent} days equivalent[/dim])"
    )

    if ls.today_seconds > 0:
        console.print(f"  [bold]Today:[/bold] {format_duration(ls.today_seconds)}")

    if ls.streak_current > 0:
        console.print(f"  [bold]🔥 Current streak:[/bold] {ls.streak_current} days")
    if ls.streak_longest > 0:
        streak_dates = ""
        if ls.streak_longest_start and ls.streak_longest_end:
            streak_dates = f" ({ls.streak_longest_start} - {ls.streak_longest_end})"
        console.print(
            f"  [bold]⭐ Longest streak:[/bold] {ls.streak_longest} days{streak_dates}"
        )

    console.print(f"  [bold]Peak time:[/bold] {ls.peak_hour}:00 — {ls.peak_hour_label}")
    console.print()

    # Day of week bar chart
    dow = ls.by_day_of_week
    max_val = max(dow.values()) if dow else 0
    console.print("  [bold]By Day of Week:[/bold]")
    for day in _DOW_ORDER:
        secs = dow.get(day, 0)
        bar = _bar(secs, max_val)
        hours_str = format_hours(secs)
        console.print(f"  {day:<10} [green]{bar}[/green] {hours_str}")
    console.print()


def _print_books(report: FullReport) -> None:
    bs = report.books
    console.rule("[bold cyan]📖 BOOKS[/bold cyan]")
    console.print(f"  ✅ [bold]Finished:[/bold] {bs.finished_count} books")
    console.print(f"  📚 [bold]In Progress:[/bold] {bs.in_progress_count} books")
    console.print(f"  📈 [bold]Completion Rate:[/bold] {bs.completion_rate}%")

    if bs.fastest_book:
        fb = bs.fastest_book
        console.print(
            f'  ⚡ [bold]Speed Demon:[/bold] [italic]"{fb.title}"[/italic] ({fb.days_to_finish} days)'
        )
    if bs.slowest_book:
        sb = bs.slowest_book
        console.print(
            f'  🐢 [bold]Slow Burn:[/bold] [italic]"{sb.title}"[/italic] ({sb.days_to_finish} days)'
        )
    if bs.average_days_to_finish > 0:
        console.print(
            f"  📊 [bold]Avg days to finish:[/bold] {bs.average_days_to_finish} days"
        )
    console.print()


def _print_authors(report: FullReport) -> None:
    authors = report.content.top_authors
    if not authors:
        return
    console.rule("[bold cyan]👤 TOP AUTHORS[/bold cyan]")
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("#", style="dim", width=3)
    table.add_column("Author", style="bold")
    table.add_column("Time", justify="right")
    table.add_column("Books", justify="right", style="dim")
    for i, author in enumerate(authors, 1):
        table.add_row(
            str(i),
            author.name,
            format_hours(author.seconds_listened),
            f"{author.book_count} books",
        )
    console.print(table)
    console.print()


def _print_narrators(report: FullReport) -> None:
    narrators = report.content.top_narrators
    if not narrators:
        return
    console.rule("[bold cyan]🎭 TOP NARRATORS[/bold cyan]")
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column("#", style="dim", width=3)
    table.add_column("Narrator", style="bold")
    table.add_column("Time", justify="right")
    for i, narrator in enumerate(narrators, 1):
        table.add_row(str(i), narrator.name, format_hours(narrator.seconds_listened))
    console.print(table)
    console.print()


def _print_genres(report: FullReport) -> None:
    genres = report.content.top_genres
    if not genres:
        return
    console.rule("[bold cyan]📊 GENRES[/bold cyan]")
    max_count = genres[0].book_count if genres else 0
    for genre in genres:
        bar = _bar(genre.book_count, max_count)
        console.print(f"  {genre.name:<20} [magenta]{bar}[/magenta] {genre.percent}%")
    console.print()


def _print_devices(report: FullReport) -> None:
    devices = report.listening.by_device
    if not devices:
        return
    console.rule("[bold cyan]📱 DEVICES[/bold cyan]")
    total = sum(devices.values())
    sorted_devices = sorted(devices.items(), key=lambda x: x[1], reverse=True)
    for name, secs in sorted_devices:
        pct = round(secs / total * 100, 1) if total > 0 else 0
        emoji = _device_emoji(name)
        console.print(f"  {emoji} {name:<25} {pct}%")
    console.print()


def _print_library(report: FullReport) -> None:
    lib = report.library
    console.rule("[bold cyan]📚 LIBRARY GROWTH[/bold cyan]")
    console.print(
        f"  📥 [bold]Added this period:[/bold] {lib.items_added_in_period} books"
        f" ({format_hours(lib.duration_added_in_period)})"
    )
    console.print(
        f"  📚 [bold]Total Library:[/bold] {lib.total_items:,} books"
        f" ({format_hours(lib.total_duration_seconds)})"
    )
    console.print(f"  ✅ [bold]Library Listened:[/bold] {lib.percent_listened}%")
    console.print(
        f"  ⏳ [bold]Backlog:[/bold] {format_hours(lib.backlog_seconds)} remaining"
    )
    if lib.estimated_clear_date:
        console.print(
            f"  📆 [bold]At current pace:[/bold] Clear by "
            f"{lib.estimated_clear_date.strftime('%B %Y')}"
        )
    console.print()


def _print_trends(report: FullReport) -> None:
    trends = report.trends
    if not trends.by_month:
        return
    console.rule("[bold cyan]📅 MONTHLY BREAKDOWN[/bold cyan]")
    sorted_months = sorted(trends.by_month.items())
    max_val = max(trends.by_month.values()) if trends.by_month else 0
    for month_key, secs in sorted_months:
        try:
            from datetime import datetime

            label = datetime.strptime(month_key, "%Y-%m").strftime("%b %Y")
        except ValueError:
            label = month_key
        bar = _bar(secs, max_val, width=15)
        console.print(f"  {label:<10} [yellow]{bar}[/yellow] {format_hours(secs)}")
    if trends.biggest_month:
        console.print(
            "\n  📅 [bold]Biggest month:[/bold] "
            + _month_label(trends.biggest_month)
            + f" ({format_hours(trends.biggest_month_seconds)})"
        )
    console.print()


def _month_label(month_key: str) -> str:
    try:
        from datetime import datetime

        return datetime.strptime(month_key, "%Y-%m").strftime("%B %Y")
    except ValueError:
        return month_key


def _print_personality(report: FullReport) -> None:
    p = report.personality
    console.rule("[bold cyan]🏆 YOUR LISTENING PERSONALITY[/bold cyan]")
    content = Text()
    content.append(f"{p.personality_type}\n", style="bold yellow")
    content.append(f"\n{p.description}\n\n", style="italic")
    content.append("Traits: ", style="bold")
    content.append(", ".join(p.traits), style="dim")
    console.print(Panel(content, box=box.ROUNDED, style="cyan"))
    console.print()


def _print_milestones(report: FullReport) -> None:
    milestones = report.milestones
    if not milestones:
        return
    milestone_str = "  •  ".join(milestones)
    content = Text(f"🎉 Milestones Unlocked:\n{milestone_str}", justify="center")
    console.print(Panel(content, box=box.ROUNDED, style="bold yellow"))

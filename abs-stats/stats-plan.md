# ABS Stats CLI Tool - Implementation Plan

A standalone Python CLI tool that generates a "Spotify Wrapped" style statistics report for Audiobookshelf, with fancy terminal formatting and JSON export.

---

## Features Summary

| Category | Stats |
|----------|-------|
| **Listening** | Total time, streak, peak hours, day-of-week patterns, device breakdown |
| **Books** | Finished count, in-progress, completion rate, fastest/slowest reads |
| **Library** | Total items, duration, size, books added in period |
| **Authors/Genres** | Top listened, time per author, genre distribution |
| **Series** | Completion %, series progress |
| **Narrators** | Most listened narrator |
| **Trends** | Monthly breakdown, listening personality |
| **Fun** | Milestones, backlog estimation, library % listened |

---

## Project Structure

```
abs-stats/
├── abs_stats/
│   ├── __init__.py           # Version info
│   ├── cli.py                # Click CLI entry point
│   ├── client.py             # ABS API client (httpx + token auth)
│   ├── models.py             # Pydantic models for all stats data
│   ├── stats/
│   │   ├── __init__.py
│   │   ├── listening.py      # Listening time, streaks, peak hours, devices
│   │   ├── library.py        # Library totals, books added in period
│   │   ├── books.py          # Finished, in-progress, fastest/slowest
│   │   ├── content.py        # Authors, genres, narrators, series
│   │   ├── trends.py         # Monthly breakdown, patterns
│   │   └── personality.py    # Fun stats & listening personality
│   ├── formatters/
│   │   ├── __init__.py
│   │   ├── rich_output.py    # Fancy Rich terminal output
│   │   └── json_export.py    # JSON export handler
│   └── utils.py              # Time formatting, date helpers
├── tests/
│   ├── __init__.py
│   ├── test_client.py
│   ├── test_listening.py
│   ├── test_library.py
│   ├── test_books.py
│   ├── test_personality.py
│   └── conftest.py           # Fixtures with sample API responses
├── requirements.txt
├── setup.py
└── README.md
```

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `httpx>=0.25.0` | Async HTTP client (lightweight) |
| `rich>=13.0.0` | Fancy terminal formatting, progress bars, tables |
| `click>=8.1.0` | CLI argument parsing |
| `pydantic>=2.0.0` | Data validation |

---

## CLI Interface

```bash
# Basic usage (default: last 12 months)
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN

# Custom time period
abs-stats --url ... --token ... --months 3      # Last 3 months
abs-stats --url ... --token ... --days 30       # Last 30 days

# JSON export
abs-stats --url ... --token ... --json stats.json

# Environment variables (optional)
export ABS_URL=https://audiobook.example.com
export ABS_TOKEN=your_token
abs-stats --months 6
```

---

## API Endpoints Used

| Endpoint | Data Retrieved |
|----------|----------------|
| `GET /api/me` | Media progress (finished/in-progress books) |
| `GET /api/me/listening-stats` | Aggregated listening time, daily history |
| `GET /api/me/listening-sessions` | Session details, device info, timestamps |
| `GET /api/libraries` | Get library IDs |
| `GET /api/libraries/{id}/stats` | Library totals, author/genre counts |
| `GET /api/libraries/{id}/items?sort=addedAt` | Items with addedAt for "books added" stats |
| `GET /api/items/{id}` | Full metadata (narrators, series, chapters) |

---

## Data Models

### Stats Output Models

```python
class ListeningStats:
    total_seconds: int
    total_formatted: str  # "847 hours 23 minutes"
    days_equivalent: float
    streak_current: int
    streak_longest: int
    streak_longest_dates: tuple[str, str]
    peak_hour: int  # 0-23
    peak_hour_label: str  # "Night Owl" / "Early Bird"
    by_day_of_week: dict[str, int]  # {"Sunday": 45720, ...}
    by_device: dict[str, int]  # {"Mobile": 67200, ...}
    today_seconds: int

class BookStats:
    finished_count: int
    in_progress_count: int
    not_started_count: int
    completion_rate: float
    fastest_book: BookInfo | None
    slowest_book: BookInfo | None
    average_days_to_finish: float

class LibraryStats:
    total_items: int
    total_duration_seconds: int
    total_size_bytes: int
    items_added_in_period: int
    duration_added_in_period: int
    percent_listened: float
    backlog_seconds: int
    estimated_clear_date: date | None

class ContentStats:
    top_authors: list[AuthorStat]
    top_genres: list[GenreStat]
    top_narrators: list[NarratorStat]
    series_progress: list[SeriesStat]

class TrendStats:
    by_month: dict[str, int]  # {"2025-01": 45720, ...}
    biggest_month: str
    biggest_month_seconds: int

class PersonalityResult:
    personality_type: str  # "The Binger"
    description: str
    traits: list[str]

class FullReport:
    period_start: date
    period_end: date
    period_label: str  # "Last 6 Months"
    listening: ListeningStats
    books: BookStats
    library: LibraryStats
    content: ContentStats
    trends: TrendStats
    personality: PersonalityResult
    milestones: list[str]
```

---

## Module Details

### 1. `abs_stats/client.py` - ABS API Client

**Responsibilities:**
- Token-based authentication
- Async HTTP requests with httpx
- Error handling and retries

**Methods:**

| Method | Endpoint | Returns |
|--------|----------|---------|
| `get_me()` | `GET /api/me` | User profile + mediaProgress array |
| `get_listening_stats()` | `GET /api/me/listening-stats` | Aggregated listening data |
| `get_listening_sessions(page, per_page)` | `GET /api/me/listening-sessions` | Paginated session history |
| `get_libraries()` | `GET /api/libraries` | List of library IDs |
| `get_library_stats(library_id)` | `GET /api/libraries/{id}/stats` | Library totals |
| `get_library_items(library_id, sort, desc)` | `GET /api/libraries/{id}/items` | Items with addedAt |
| `get_item(item_id)` | `GET /api/items/{id}` | Full item metadata |

---

### 2. `abs_stats/stats/listening.py` - Listening Stats

**Functions:**

| Function | Input | Output |
|----------|-------|--------|
| `calculate_total_time(listening_stats)` | API response | Total seconds, formatted string |
| `calculate_streaks(days_dict, period_start)` | days object | Current streak, longest streak |
| `calculate_peak_hour(sessions)` | Session list | Peak hour (0-23), label |
| `calculate_day_of_week(listening_stats)` | API response | Dict of day -> seconds |
| `calculate_device_breakdown(sessions)` | Session list | Dict of device -> seconds |

**Streak Logic:**
```python
# Iterate through date range, count consecutive days with listening > 0
# Track current streak and longest streak with start/end dates
```

**Peak Hour Logic:**
```python
# Extract hour from each session's startedAt timestamp
# Bucket into hours 0-23, find max
# Classify: 5-9 "Early Bird", 9-17 "Daytime", 17-21 "Evening", 21-5 "Night Owl"
```

---

### 3. `abs_stats/stats/library.py` - Library Stats

**Functions:**

| Function | Input | Output |
|----------|-------|--------|
| `calculate_library_totals(library_stats)` | API response | Total items, duration, size |
| `calculate_books_added(items, period_start)` | Items with addedAt | Count, duration added |
| `calculate_backlog(total_duration, listened)` | Totals | Remaining seconds |
| `estimate_clear_date(backlog, avg_daily)` | Seconds, rate | Estimated date |

**Books Added Logic:**
```python
# Filter items where addedAt >= period_start timestamp
# Sum count and duration of filtered items
```

---

### 4. `abs_stats/stats/books.py` - Book Progress Stats

**Functions:**

| Function | Input | Output |
|----------|-------|--------|
| `calculate_book_counts(media_progress)` | Progress array | Finished, in-progress, not started |
| `calculate_completion_rate(finished, total)` | Counts | Percentage |
| `find_fastest_slowest(media_progress, items)` | Progress + metadata | BookInfo for each |

**Fastest/Slowest Logic:**
```python
# For finished books: days_to_finish = finishedAt - startedAt
# Sort by days_to_finish, return min (fastest) and max (slowest)
```

---

### 5. `abs_stats/stats/content.py` - Author/Genre/Narrator Stats

**Functions:**

| Function | Input | Output |
|----------|-------|--------|
| `calculate_top_authors(listening_stats)` | items object | Top 10 by time |
| `calculate_top_genres(listening_stats, library_stats)` | Combined | Genre distribution |
| `calculate_top_narrators(sessions, items_cache)` | Sessions + metadata | Top 10 by time |
| `calculate_series_progress(media_progress, items)` | Progress + metadata | Series completion % |

**Narrator Logic:**
```python
# For each session, fetch item metadata (cache results)
# Extract narrator(s), sum time per narrator
# Sort by total time
```

---

### 6. `abs_stats/stats/personality.py` - Listening Personality

**Personality Types:**

| Type | Criteria |
|------|----------|
| **The Binger** | Avg session > 2 hours, finishes books in < 7 days avg |
| **The Steady Reader** | Low variance in daily listening, 5+ days/week avg |
| **The Night Owl** | > 60% listening after 9pm |
| **The Commuter** | Peak hours 7-9am or 5-7pm |
| **The Multitasker** | Many short sessions (< 30 min avg), throughout day |

**Logic:**
```python
# Score each personality type based on listening patterns
# Return highest scoring type with description
```

**Milestones:**
```python
MILESTONES = {
    "books_10": "First Steps (10 books)",
    "books_50": "Bookworm (50 books)",
    "books_100": "Century Club (100 books)",
    "hours_100": "100 Hour Listener",
    "hours_500": "500 Hour Veteran",
    "hours_1000": "1000 Hour Legend",
    "streak_7": "Week Warrior (7-day streak)",
    "streak_30": "Month Master (30-day streak)",
    "streak_100": "Streak Centurion (100-day streak)",
}
```

---

### 7. `abs_stats/formatters/rich_output.py` - Terminal Formatter

**Uses Rich library for:**
- `Panel` - Boxed headers
- `Table` - Formatted tables
- `Progress` - Bar charts for genres/days
- `Console` - Colored output
- Emoji headers for sections

**Sections:**
1. Header panel (period info)
2. Listening Time section
3. Books section
4. Top Authors table
5. Top Narrators table
6. Genres bar chart
7. Devices breakdown
8. Library Growth section
9. Personality panel
10. Milestones footer

---

### 8. `abs_stats/formatters/json_export.py` - JSON Export

```python
def export_to_json(report: FullReport, filepath: str) -> None:
    """Export full report to JSON file."""
    with open(filepath, "w") as f:
        json.dump(report.model_dump(), f, indent=2, default=str)
```

---

### 9. `abs_stats/cli.py` - CLI Entry Point

```python
@click.command()
@click.option("--url", envvar="ABS_URL", required=True, help="Audiobookshelf URL")
@click.option("--token", envvar="ABS_TOKEN", required=True, help="API token")
@click.option("--months", default=12, help="Number of months to analyze")
@click.option("--days", default=None, type=int, help="Number of days (overrides --months)")
@click.option("--json", "json_path", default=None, help="Export to JSON file")
def main(url, token, months, days, json_path):
    """Generate Audiobookshelf listening statistics."""
    asyncio.run(run_stats(url, token, months, days, json_path))
```

---

## Sample Output (Fancy CLI)

```
╭──────────────────────────────────────────────────────────────╮
│                    📚 YOUR YEAR IN AUDIO                     │
│                    January - December 2025                   │
╰──────────────────────────────────────────────────────────────╯

🎧 LISTENING TIME
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Total: 847 hours 23 minutes (35 days straight!)

   📅 Your biggest month: October (42 hours)
   🌙 You're a Night Owl - 68% listening after 9pm
   🔥 Longest streak: 47 days (Sep 3 - Oct 19)

   By Day of Week:
   Sun ████████████████████ 127h
   Sat ███████████████      98h
   Fri ██████████           62h
   ...

📖 BOOKS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   ✅ Finished: 34 books
   📚 In Progress: 7 books
   📈 Completion Rate: 83%

   ⚡ Speed Demon: "Project Hail Mary" (3 days)
   🐢 Slow Burn: "Erta" (47 days)

👤 TOP AUTHORS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   1. Brandon Sanderson      127 hours (15 books)
   2. James S.A. Corey        89 hours (9 books)
   3. Joe Abercrombie         67 hours (6 books)

🎭 TOP NARRATORS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   1. Steven Pacey            89 hours
   2. Jefferson Mays          67 hours
   3. Tim Gerard Reynolds     52 hours

📊 GENRES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   Fantasy      ████████████████████ 73%
   Sci-Fi       ████████             18%
   LitRPG       ███                   9%

📱 DEVICES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   📱 Mobile (Android)   82%
   💻 Web                12%
   🖥️  Desktop            6%

📚 LIBRARY GROWTH
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   📥 Added this period: 47 books (312 hours)
   📚 Total Library: 234 books (1,847 hours)
   ✅ Library Listened: 23%
   ⏳ Backlog: 1,420 hours remaining
   📆 At current pace: Clear by March 2027

🏆 YOUR LISTENING PERSONALITY: The Binger
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
   You devour books in intense bursts, often finishing
   multiple books in a single weekend. Your peak sessions
   average 3+ hours!

╭──────────────────────────────────────────────────────────────╮
│  🎉 Milestones Unlocked: 100 Books Club, 500 Hour Listener  │
╰──────────────────────────────────────────────────────────────╯
```

---

## Execution Flow

```
1. CLI parses args (--months/--days, --url, --token, --json)
2. Calculate period_start date from months/days
3. Create ABS client with token
4. Fetch data in parallel:
   - get_me() -> media progress
   - get_listening_stats() -> aggregated stats
   - get_listening_sessions() -> all sessions (paginated)
   - get_libraries() -> library IDs
   - get_library_stats() -> per library
   - get_library_items() -> items with addedAt
5. Calculate all stats modules
6. Determine personality type
7. Check milestones
8. Build FullReport model
9. If --json: export to file
10. Print fancy Rich output to terminal
```

---

## Testing Strategy

| Test File | Coverage |
|-----------|----------|
| `test_client.py` | Mock API responses, error handling |
| `test_listening.py` | Streak calculation, peak hours, device parsing |
| `test_library.py` | Books added filtering, backlog estimation |
| `test_books.py` | Fastest/slowest calculation, completion rate |
| `test_personality.py` | Personality type scoring |

**Fixtures:** Sample API responses from real ABS data (anonymized)

---

## Implementation Tasks

| # | Task | Priority | Status |
|---|------|----------|--------|
| 1 | Project setup (structure, dependencies, setup.py) | High | Pending |
| 2 | ABS API client (auth, endpoints) | High | Pending |
| 3 | Listening stats module | High | Pending |
| 4 | Library stats module (including addedAt) | High | Pending |
| 5 | Book progress stats module | High | Pending |
| 6 | Author/genre/narrator stats module | Medium | Pending |
| 7 | Trends & patterns module | Medium | Pending |
| 8 | Fun stats & personality calculator | Medium | Pending |
| 9 | Rich terminal formatter | High | Pending |
| 10 | JSON export | Medium | Pending |
| 11 | CLI entry point & arg parsing | High | Pending |
| 12 | Testing | Medium | Pending |
| 13 | Update MASTER_TODO.md | Low | Pending |

**Estimated Time**: 2-3 hours

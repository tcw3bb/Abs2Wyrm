# abs-stats

A "Spotify Wrapped" style statistics CLI for [Audiobookshelf](https://www.audiobookshelf.org/). Generate a rich terminal report of your listening habits, book progress, library growth, and more.

## Features

- **Listening time** — total hours, daily streaks, peak listening hour, day-of-week breakdown
- **Books** — finished count, in-progress, fastest and slowest reads, completion rate
- **Top authors, narrators, genres** — ranked by time listened
- **Series progress** — completion percentage per series
- **Library growth** — books added in period, backlog size, estimated clear date
- **Monthly trends** — bar chart of listening by month
- **Listening personality** — The Binger, Night Owl, Steady Reader, Commuter, or Multitasker
- **Milestones** — achievement unlocks (100 Hour Listener, Week Warrior, etc.)
- **JSON export** — full report as machine-readable JSON

---

## Requirements

- Python 3.11+
- An Audiobookshelf server with API access

---

## Installation

```bash
# From the abs-stats directory
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -e .
```

This registers the `abs-stats` command inside the virtual environment. The command is **not** a standalone file — it lives in `venv/bin/abs-stats` and is only available after activating the venv.

> **Every time you open a new terminal**, activate the venv before running:
> ```bash
> source venv/bin/activate
> ```
> Your prompt will change to show `(venv)` when it's active.

---

## Getting Your API Token

1. Open your Audiobookshelf web UI
2. Go to **Settings → Users → (your user) → API Token**
3. Copy the token

---

## Usage

> Make sure you've activated the venv first: `source venv/bin/activate`

### Basic — last 12 months (default)

```bash
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN
```

### Custom time period

```bash
# Last 3 months
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN --months 3

# Last 30 days
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN --days 30

# Last 6 months
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN --months 6
```

### Export to JSON

```bash
abs-stats --url https://audiobook.example.com --token YOUR_TOKEN --json stats.json
```

### Using environment variables (recommended)

Set your credentials once so you don't have to type them every run:

```bash
export ABS_URL=https://audiobook.example.com
export ABS_TOKEN=your_token_here

# Then run without flags
abs-stats
abs-stats --months 3
abs-stats --days 90 --json my-stats.json
```

Add the exports to your `~/.bashrc` or `~/.zshrc` to make them permanent.

---

## Sample Output

```
╭──────────────────────────────────────────────────────────────╮
│                    📚 YOUR YEAR IN AUDIO                     │
│                    January 2025 - December 2025              │
╰──────────────────────────────────────────────────────────────╯

─────────────────────── 🎧 LISTENING TIME ───────────────────────
  Total: 847 hours 23 minutes  (35.3 days equivalent)
  Today: 2 hours 15 minutes
  🔥 Current streak: 12 days
  ⭐ Longest streak: 47 days (Sep 03 - Oct 19)
  Peak time: 22:00 — Night Owl

  By Day of Week:
  Sunday     ████████████████████ 127.0h
  Saturday   ███████████████      98.3h
  Friday     ██████████           62.1h
  Monday     ████████             51.0h
  ...

─────────────────────────── 📖 BOOKS ────────────────────────────
  ✅ Finished: 34 books
  📚 In Progress: 7 books
  📈 Completion Rate: 83.0%
  ⚡ Speed Demon: "Project Hail Mary" (3.0 days)
  🐢 Slow Burn: "The Way of Kings" (47.0 days)
  📊 Avg days to finish: 14.2 days

──────────────────────── 👤 TOP AUTHORS ─────────────────────────
   1  Brandon Sanderson        127.0h   15 books
   2  James S.A. Corey          89.4h    9 books
   3  Joe Abercrombie           67.2h    6 books

──────────────────────── 🎭 TOP NARRATORS ───────────────────────
   1  Steven Pacey              89.4h
   2  Jefferson Mays            67.2h
   3  Tim Gerard Reynolds       52.1h

──────────────────────────── 📊 GENRES ─────────────────────────
  Fantasy              ████████████████████ 73.0%
  Sci-Fi               ████████             18.0%
  LitRPG               ███                   9.0%

────────────────────────── 📱 DEVICES ──────────────────────────
  📱 ABS Android              82.0%
  💻 ABS Web App              12.0%
  🖥️  ABS Desktop              6.0%

──────────────────────── 📚 LIBRARY GROWTH ─────────────────────
  📥 Added this period: 47 books (312.4h)
  📚 Total Library: 234 books (1,847.0h)
  ✅ Library Listened: 45.8%
  ⏳ Backlog: 1,000.5h remaining
  📆 At current pace: Clear by March 2027

──────────────────────── 📅 MONTHLY BREAKDOWN ──────────────────
  Jan 2025   ███████        42.1h
  Feb 2025   █████          31.0h
  Oct 2025   ███████████    68.4h
  ...

────────────── 🏆 YOUR LISTENING PERSONALITY ───────────────────
╭──────────────────────────────────────────────────────────────╮
│ The Night Owl                                                │
│                                                              │
│ The world sleeps, you listen. Late-night audio sessions      │
│ are your signature — the best stories come alive after dark. │
│                                                              │
│ Traits: Late-night listener, 9pm+ sessions, Nocturnal habits │
╰──────────────────────────────────────────────────────────────╯

╭──────────────────────────────────────────────────────────────╮
│  🎉 Milestones Unlocked:                                     │
│  100 Hour Listener  •  500 Hour Veteran  •  Week Warrior     │
╰──────────────────────────────────────────────────────────────╯
```

---

## JSON Export Format

When using `--json stats.json`, the output file contains the full report:

```json
{
  "period_start": "2025-01-01",
  "period_end": "2025-12-31",
  "period_label": "Last 12 Months",
  "listening": {
    "total_seconds": 3050280,
    "total_formatted": "847 hours 23 minutes",
    "streak_current": 12,
    "streak_longest": 47,
    "peak_hour": 22,
    "peak_hour_label": "Night Owl",
    "by_day_of_week": { "Sunday": 457200, "Monday": 183600, ... },
    "by_device": { "ABS Android": 2500000, ... }
  },
  "books": {
    "finished_count": 34,
    "in_progress_count": 7,
    "completion_rate": 83.0,
    "fastest_book": { "title": "Project Hail Mary", "days_to_finish": 3.0 },
    "slowest_book": { "title": "The Way of Kings", "days_to_finish": 47.0 }
  },
  "library": { ... },
  "content": { "top_authors": [...], "top_genres": [...], "top_narrators": [...] },
  "trends": { "by_month": { "2025-01": 151560, ... } },
  "personality": { "personality_type": "The Night Owl", ... },
  "milestones": ["100 Hour Listener", "500 Hour Veteran", "Week Warrior"]
}
```

---

## Running Tests

```bash
source venv/bin/activate
python -m pytest tests/ -v --override-ini="addopts="
```

---

## Options Reference

| Option | Env Var | Default | Description |
|--------|---------|---------|-------------|
| `--url` | `ABS_URL` | — | Audiobookshelf server URL |
| `--token` | `ABS_TOKEN` | — | API token |
| `--months` | — | `12` | Months of history to analyze |
| `--days` | — | — | Days of history (overrides `--months`) |
| `--json FILE` | — | — | Export report to JSON file |

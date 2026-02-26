"""Listening personality calculator and milestones."""

from __future__ import annotations

from abs_stats.models import BookStats, ListeningStats, PersonalityResult

MILESTONES = {
    "books_10": "First Steps (10 books finished)",
    "books_50": "Bookworm (50 books finished)",
    "books_100": "Century Club (100 books finished)",
    "hours_100": "100 Hour Listener",
    "hours_500": "500 Hour Veteran",
    "hours_1000": "1000 Hour Legend",
    "streak_7": "Week Warrior (7-day streak)",
    "streak_30": "Month Master (30-day streak)",
    "streak_100": "Streak Centurion (100-day streak)",
}

PERSONALITY_TYPES = {
    "The Binger": {
        "description": (
            "You devour books in intense bursts, often finishing multiple books "
            "in a single weekend. Your peak sessions average 3+ hours!"
        ),
        "traits": ["Long sessions", "Fast finishes", "Intense focus"],
    },
    "The Steady Reader": {
        "description": (
            "Consistency is your superpower. You listen almost every day, "
            "building impressive totals through daily habits."
        ),
        "traits": ["Daily listener", "Low variance", "Reliable streaks"],
    },
    "The Night Owl": {
        "description": (
            "The world sleeps, you listen. Late-night audio sessions are your "
            "signature — the best stories come alive after dark."
        ),
        "traits": ["Late-night listener", "9pm+ sessions", "Nocturnal habits"],
    },
    "The Commuter": {
        "description": (
            "Your commute is your bookshelf. Morning and evening rush hours "
            "are prime listening time for you."
        ),
        "traits": ["Rush hour listener", "Regular schedule", "Commute optimizer"],
    },
    "The Multitasker": {
        "description": (
            "Short sessions throughout the day add up to something impressive. "
            "You listen while cooking, walking, working — always multitasking."
        ),
        "traits": ["Short frequent sessions", "Throughout the day", "Always listening"],
    },
}


def calculate_personality(
    listening: ListeningStats,
    books: BookStats,
    sessions: list[dict],
) -> PersonalityResult:
    """Score each personality type and return the best match."""
    scores: dict[str, float] = dict.fromkeys(PERSONALITY_TYPES, 0.0)

    if not sessions:
        return PersonalityResult(
            personality_type="The Steady Reader",
            description=PERSONALITY_TYPES["The Steady Reader"]["description"],
            traits=PERSONALITY_TYPES["The Steady Reader"]["traits"],
        )

    # Average session duration in seconds
    avg_session = sum(s.get("timeListening") or 0 for s in sessions) / len(sessions)

    # Binger: avg session > 2 hours AND fast avg finish
    if avg_session > 7200:
        scores["The Binger"] += 3
    elif avg_session > 3600:
        scores["The Binger"] += 1
    if books.average_days_to_finish > 0 and books.average_days_to_finish < 7:
        scores["The Binger"] += 2

    # Steady Reader: low streak variance, listening 5+ days/week
    days_with_listening = sum(1 for v in listening.by_day_of_week.values() if v > 0)
    if days_with_listening >= 6:
        scores["The Steady Reader"] += 3
    elif days_with_listening >= 5:
        scores["The Steady Reader"] += 2
    if listening.streak_current >= 14:
        scores["The Steady Reader"] += 2

    # Night Owl: peak hour after 21
    if listening.peak_hour >= 21 or listening.peak_hour < 5:
        scores["The Night Owl"] += 4
    elif listening.peak_hour >= 19:
        scores["The Night Owl"] += 1

    # Commuter: peak 7-9 or 17-19
    if 7 <= listening.peak_hour < 9 or 17 <= listening.peak_hour < 19:
        scores["The Commuter"] += 4

    # Multitasker: short sessions (< 30 min avg)
    if avg_session < 1800:
        scores["The Multitasker"] += 4
    elif avg_session < 3600:
        scores["The Multitasker"] += 2

    best = max(scores, key=lambda k: scores[k])
    info = PERSONALITY_TYPES[best]
    return PersonalityResult(
        personality_type=best,
        description=info["description"],
        traits=info["traits"],
    )


def check_milestones(
    listening: ListeningStats,
    books: BookStats,
) -> list[str]:
    """Return list of milestone labels achieved."""
    achieved = []
    hours = listening.total_seconds / 3600

    if books.finished_count >= 10:
        achieved.append(MILESTONES["books_10"])
    if books.finished_count >= 50:
        achieved.append(MILESTONES["books_50"])
    if books.finished_count >= 100:
        achieved.append(MILESTONES["books_100"])
    if hours >= 100:
        achieved.append(MILESTONES["hours_100"])
    if hours >= 500:
        achieved.append(MILESTONES["hours_500"])
    if hours >= 1000:
        achieved.append(MILESTONES["hours_1000"])
    if listening.streak_longest >= 7:
        achieved.append(MILESTONES["streak_7"])
    if listening.streak_longest >= 30:
        achieved.append(MILESTONES["streak_30"])
    if listening.streak_longest >= 100:
        achieved.append(MILESTONES["streak_100"])

    return achieved

"""Shared test fixtures with sample ABS API responses."""

from __future__ import annotations

import pytest


@pytest.fixture
def sample_listening_stats() -> dict:
    return {
        "totalTime": 3_050_280_000,  # ~847 hours in ms
        "numSessions": 312,
        "days": {
            "2025-01-01": 3600,
            "2025-01-02": 7200,
            "2025-01-03": 5400,
            "2025-01-04": 0,
            "2025-01-05": 3600,
            "2025-01-06": 7200,
            "2025-01-07": 3600,
            "2025-02-10": 14400,
            "2025-03-15": 10800,
            "2025-10-01": 9000,
            "2025-10-02": 9000,
            "2025-10-03": 9000,
        },
        "items": [
            {
                "id": "item-1",
                "timeListening": 457_200_000,  # ~127h in ms
                "metadata": {"authorName": "Brandon Sanderson"},
            },
            {
                "id": "item-2",
                "timeListening": 320_400_000,  # ~89h in ms
                "metadata": {"authorName": "James S.A. Corey"},
            },
        ],
    }


@pytest.fixture
def sample_sessions() -> list[dict]:
    return [
        {
            "id": "sess-1",
            "libraryItemId": "item-1",
            "startedAt": 1_735_689_600_000,  # 2025-01-01 00:00 UTC (ms)
            "timeListening": 10_800_000,  # 3h in ms
            "deviceInfo": {"clientName": "ABS Android"},
        },
        {
            "id": "sess-2",
            "libraryItemId": "item-2",
            "startedAt": 1_735_776_000_000,  # 2025-01-02 00:00 UTC (ms)
            "timeListening": 3_600_000,  # 1h
            "deviceInfo": {"clientName": "ABS Web App"},
        },
        {
            "id": "sess-3",
            "libraryItemId": "item-1",
            "startedAt": 1_735_862_400_000 + (22 * 3600 * 1000),  # night time
            "timeListening": 7_200_000,  # 2h
            "deviceInfo": {"clientName": "ABS Android"},
        },
    ]


@pytest.fixture
def sample_media_progress() -> list[dict]:
    return [
        {
            "libraryItemId": "item-1",
            "isFinished": True,
            "currentTime": 0,
            "startedAt": 1_735_689_600_000,
            "finishedAt": 1_735_689_600_000 + (3 * 86_400_000),  # 3 days later
        },
        {
            "libraryItemId": "item-2",
            "isFinished": True,
            "currentTime": 0,
            "startedAt": 1_735_776_000_000,
            "finishedAt": 1_735_776_000_000 + (47 * 86_400_000),  # 47 days later
        },
        {
            "libraryItemId": "item-3",
            "isFinished": False,
            "currentTime": 3600,
        },
        {
            "libraryItemId": "item-4",
            "isFinished": False,
            "currentTime": 0,
        },
    ]


@pytest.fixture
def sample_items_cache() -> dict[str, dict]:
    return {
        "item-1": {
            "id": "item-1",
            "media": {
                "duration": 42000,
                "metadata": {
                    "title": "Project Hail Mary",
                    "authorName": "Andy Weir",
                    "narrators": ["Ray Porter"],
                    "series": [{"name": "Standalone"}],
                },
            },
        },
        "item-2": {
            "id": "item-2",
            "media": {
                "duration": 169000,
                "metadata": {
                    "title": "Erta",
                    "authorName": "Brandon Sanderson",
                    "narrators": ["Michael Kramer", "Kate Reading"],
                    "series": [{"name": "The Stormlight Archive"}],
                },
            },
        },
        "item-3": {
            "id": "item-3",
            "media": {
                "duration": 50000,
                "metadata": {
                    "title": "Leviathan Wakes",
                    "authorName": "James S.A. Corey",
                    "narrators": ["Jefferson Mays"],
                    "series": [{"name": "The Expanse"}],
                },
            },
        },
    }


@pytest.fixture
def sample_library_data() -> list[dict]:
    return [
        {
            "library": {"id": "lib-1", "name": "Audiobooks"},
            "stats": {
                "totalItems": 234,
                "totalDuration": 6_650_000,  # ~1847h in seconds -> stored as ms/1000
                "totalSize": 500_000_000_000,
                "genres": [
                    {"genre": "Fantasy", "count": 170},
                    {"genre": "Sci-Fi", "count": 42},
                    {"genre": "LitRPG", "count": 22},
                ],
            },
            "items": [
                {
                    "id": "item-1",
                    "addedAt": 1_735_689_600_000,  # 2025-01-01 ms
                    "media": {"duration": 42000},
                },
                {
                    "id": "item-2",
                    "addedAt": 1_609_459_200_000,  # 2021-01-01 (old)
                    "media": {"duration": 169000},
                },
            ],
        }
    ]

"""JSON export handler."""

from __future__ import annotations

import json

from abs_stats.models import FullReport


def export_to_json(report: FullReport, filepath: str) -> None:
    """Export full report to JSON file."""
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(), f, indent=2, default=str)

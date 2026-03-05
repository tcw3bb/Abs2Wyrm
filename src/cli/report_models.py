"""
Report models for CLI command output.

Provides structured data models for command results and reports.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class BookImportStatus(str, Enum):
    """Status of a book import operation."""

    SYNCED = "synced"
    SKIPPED = "skipped"
    FAILED = "failed"
    ALREADY_MAPPED = "already_mapped"
    DRY_RUN = "dry_run"


class PeriodType(str, Enum):
    """Time period for filtering books."""

    YEAR = "year"
    MONTH = "month"
    ALL = "all"


@dataclass
class BookImportResult:
    """Result of importing a single book."""

    library_item_id: str
    title: str
    author: str
    status: BookImportStatus
    message: str
    bookwyrm_book_id: int | None = None
    finished_at: int | None = None


@dataclass
class ImportAllBooksReport:
    """Report for import-all-books command."""

    period: PeriodType
    started_at: datetime
    completed_at: datetime | None = None
    dry_run: bool = False
    total_found: int = 0
    already_mapped: int = 0
    needs_sync: int = 0
    synced_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    books: list[BookImportResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add_book(self, result: BookImportResult) -> None:
        """Add a book result to the report."""
        self.books.append(result)
        if result.status == BookImportStatus.SYNCED:
            self.synced_count += 1
        elif result.status == BookImportStatus.SKIPPED:
            self.skipped_count += 1
        elif result.status == BookImportStatus.FAILED:
            self.failed_count += 1
        elif result.status == BookImportStatus.ALREADY_MAPPED:
            self.already_mapped += 1

    def add_error(self, error: str) -> None:
        """Add an error message to the report."""
        self.errors.append(error)

    def to_dict(self) -> dict[str, Any]:
        """Convert report to dictionary."""
        return {
            "period": self.period.value,
            "started_at": self.started_at.isoformat(),
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "dry_run": self.dry_run,
            "summary": {
                "total_found": self.total_found,
                "already_mapped": self.already_mapped,
                "needs_sync": self.needs_sync,
                "synced": self.synced_count,
                "skipped": self.skipped_count,
                "failed": self.failed_count,
            },
            "books": [
                {
                    "library_item_id": b.library_item_id,
                    "title": b.title,
                    "author": b.author,
                    "status": b.status.value,
                    "message": b.message,
                    "bookwyrm_book_id": b.bookwyrm_book_id,
                }
                for b in self.books
            ],
            "errors": self.errors,
        }

    def get_summary(self) -> str:
        """Get human-readable summary."""
        lines = [
            f"Period: {self.period.value}",
            f"Dry Run: {'Yes' if self.dry_run else 'No'}",
            f"Total Found: {self.total_found}",
            f"Already Mapped: {self.already_mapped}",
            f"Needs Sync: {self.needs_sync}",
            "",
            "Results:",
            f"  Synced: {self.synced_count}",
            f"  Skipped: {self.skipped_count}",
            f"  Failed: {self.failed_count}",
        ]
        if self.errors:
            lines.append("")
            lines.append("Errors:")
            for err in self.errors:
                lines.append(f"  - {err}")
        return "\n".join(lines)

"""
Unit tests for import-all-books command.

Tests command registration, argument parsing, and execution.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from src.cli.report_models import (
    BookImportResult,
    BookImportStatus,
    ImportAllBooksReport,
    PeriodType,
)


class TestBookImportStatus:
    """Tests for BookImportStatus enum."""

    def test_status_values(self):
        """Test all status enum values."""
        assert BookImportStatus.SYNCED.value == "synced"
        assert BookImportStatus.SKIPPED.value == "skipped"
        assert BookImportStatus.FAILED.value == "failed"
        assert BookImportStatus.ALREADY_MAPPED.value == "already_mapped"
        assert BookImportStatus.DRY_RUN.value == "dry_run"


class TestPeriodType:
    """Tests for PeriodType enum."""

    def test_period_values(self):
        """Test all period enum values."""
        assert PeriodType.YEAR.value == "year"
        assert PeriodType.MONTH.value == "month"
        assert PeriodType.ALL.value == "all"


class TestBookImportResult:
    """Tests for BookImportResult dataclass."""

    def test_creation(self):
        """Test creating a BookImportResult."""
        result = BookImportResult(
            library_item_id="lib-123",
            title="Test Book",
            author="Test Author",
            status=BookImportStatus.SYNCED,
            message="Successfully synced",
            bookwyrm_book_id=42,
            finished_at=1234567890000,
        )

        assert result.library_item_id == "lib-123"
        assert result.title == "Test Book"
        assert result.author == "Test Author"
        assert result.status == BookImportStatus.SYNCED
        assert result.message == "Successfully synced"
        assert result.bookwyrm_book_id == 42
        assert result.finished_at == 1234567890000

    def test_optional_fields(self):
        """Test creating result with optional fields as None."""
        result = BookImportResult(
            library_item_id="lib-123",
            title="Test Book",
            author="Test Author",
            status=BookImportStatus.FAILED,
            message="Error occurred",
        )

        assert result.bookwyrm_book_id is None
        assert result.finished_at is None


class TestImportAllBooksReport:
    """Tests for ImportAllBooksReport dataclass."""

    def test_creation(self):
        """Test creating an ImportAllBooksReport."""
        report = ImportAllBooksReport(
            period=PeriodType.YEAR,
            started_at=datetime.now(UTC),
            dry_run=True,
        )

        assert report.period == PeriodType.YEAR
        assert report.dry_run is True
        assert report.total_found == 0
        assert report.already_mapped == 0
        assert report.needs_sync == 0
        assert report.synced_count == 0
        assert report.skipped_count == 0
        assert report.failed_count == 0
        assert report.books == []
        assert report.errors == []

    def test_add_book_synced(self):
        """Test adding a synced book to report."""
        report = ImportAllBooksReport(
            period=PeriodType.MONTH,
            started_at=datetime.now(UTC),
        )

        result = BookImportResult(
            library_item_id="lib-1",
            title="Book 1",
            author="Author 1",
            status=BookImportStatus.SYNCED,
            message="Synced successfully",
        )
        report.add_book(result)

        assert report.synced_count == 1
        assert report.skipped_count == 0
        assert report.failed_count == 0

    def test_add_book_skipped(self):
        """Test adding a skipped book to report."""
        report = ImportAllBooksReport(
            period=PeriodType.ALL,
            started_at=datetime.now(UTC),
        )

        result = BookImportResult(
            library_item_id="lib-2",
            title="Book 2",
            author="Author 2",
            status=BookImportStatus.SKIPPED,
            message="Already synced",
        )
        report.add_book(result)

        assert report.synced_count == 0
        assert report.skipped_count == 1
        assert report.failed_count == 0

    def test_add_book_failed(self):
        """Test adding a failed book to report."""
        report = ImportAllBooksReport(
            period=PeriodType.YEAR,
            started_at=datetime.now(UTC),
        )

        result = BookImportResult(
            library_item_id="lib-3",
            title="Book 3",
            author="Author 3",
            status=BookImportStatus.FAILED,
            message="Network error",
        )
        report.add_book(result)

        assert report.synced_count == 0
        assert report.skipped_count == 0
        assert report.failed_count == 1

    def test_add_book_already_mapped(self):
        """Test adding an already mapped book to report."""
        report = ImportAllBooksReport(
            period=PeriodType.YEAR,
            started_at=datetime.now(UTC),
        )

        result = BookImportResult(
            library_item_id="lib-4",
            title="Book 4",
            author="Author 4",
            status=BookImportStatus.ALREADY_MAPPED,
            message="Already has mapping",
        )
        report.add_book(result)

        assert report.already_mapped == 1

    def test_add_error(self):
        """Test adding error messages to report."""
        report = ImportAllBooksReport(
            period=PeriodType.YEAR,
            started_at=datetime.now(UTC),
        )

        report.add_error("Connection timeout")
        report.add_error("Authentication failed")

        assert len(report.errors) == 2
        assert "Connection timeout" in report.errors

    def test_to_dict(self):
        """Test converting report to dictionary."""
        report = ImportAllBooksReport(
            period=PeriodType.MONTH,
            started_at=datetime(2024, 1, 1, 12, 0, 0),
            completed_at=datetime(2024, 1, 1, 12, 5, 0),
            dry_run=False,
            total_found=10,
            already_mapped=3,
            needs_sync=7,
            synced_count=5,
            skipped_count=1,
            failed_count=1,
        )

        report.add_error("Test error")

        result = report.to_dict()

        assert result["period"] == "month"
        assert result["dry_run"] is False
        assert result["summary"]["total_found"] == 10
        assert result["summary"]["already_mapped"] == 3
        assert result["summary"]["needs_sync"] == 7
        assert result["summary"]["synced"] == 5
        assert result["summary"]["skipped"] == 1
        assert result["summary"]["failed"] == 1
        assert result["errors"] == ["Test error"]

    def test_get_summary(self):
        """Test getting human-readable summary."""
        report = ImportAllBooksReport(
            period=PeriodType.YEAR,
            started_at=datetime.now(UTC),
            dry_run=True,
            total_found=10,
            already_mapped=2,
            needs_sync=8,
            synced_count=6,
            skipped_count=1,
            failed_count=1,
        )
        report.add_error("Network error")

        summary = report.get_summary()

        assert "Period: year" in summary
        assert "Dry Run: Yes" in summary
        assert "Total Found: 10" in summary
        assert "Already Mapped: 2" in summary
        assert "Needs Sync: 8" in summary
        assert "Synced: 6" in summary
        assert "Skipped: 1" in summary
        assert "Failed: 1" in summary
        assert "Errors:" in summary
        assert "Network error" in summary


class TestFilterByPeriod:
    """Tests for filter_by_period function."""

    def test_filter_all(self):
        """Test filtering with period=all returns all finished books."""
        from src.cli.commands.import_all_books import filter_by_period

        progress = [
            {"libraryItemId": "1", "isFinished": True, "finishedAt": 1000},
            {"libraryItemId": "2", "isFinished": True, "finishedAt": 2000},
            {"libraryItemId": "3", "isFinished": False},
        ]

        result = filter_by_period(progress, "all")

        assert len(result) == 2

    def test_filter_unfinished(self):
        """Test that unfinished books are filtered out."""
        from src.cli.commands.import_all_books import filter_by_period

        progress = [
            {"libraryItemId": "1", "isFinished": False},
            {"libraryItemId": "2", "isFinished": False},
        ]

        result = filter_by_period(progress, "year")

        assert len(result) == 0

    def test_filter_none_finished_at(self):
        """Test that books with None finishedAt are filtered out."""
        from src.cli.commands.import_all_books import filter_by_period

        progress = [
            {"libraryItemId": "1", "isFinished": True, "finishedAt": None},
            {"libraryItemId": "2", "isFinished": True, "finishedAt": 9999999999999},
        ]

        result = filter_by_period(progress, "year")

        assert len(result) == 1
        assert result[0]["libraryItemId"] == "2"


class TestImportCommandRegistration:
    """Tests for command registration."""

    def test_command_registered(self):
        """Test import-all-books command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("import-all-books")
        assert registry.has_command("import")
        assert registry.has_command("sync")

    def test_parser_creation(self):
        """Test parser is created with correct arguments."""
        from src.cli.commands.import_all_books import create_import_parser

        parser = create_import_parser()

        args = parser.parse_args(["--period=month", "--force", "--dry-run"])
        assert args.period == "month"
        assert args.force is True
        assert args.dry_run is True

    def test_parser_defaults(self):
        """Test parser has correct default values."""
        from src.cli.commands.import_all_books import create_import_parser

        parser = create_import_parser()
        args = parser.parse_args([])

        assert args.period == "year"
        assert args.force is False
        assert args.dry_run is False
        assert args.backfill_progress is False
        assert args.user_id is None


class TestFetchAbsProgress:
    """Tests for ABS progress retrieval helper."""

    @pytest.mark.asyncio
    async def test_fetch_abs_progress_uses_public_client_api(self):
        """Test fetch_abs_progress delegates to public ABS client method."""
        from src.cli.commands.import_all_books import fetch_abs_progress

        mock_client = AsyncMock()
        mock_client.get_current_user_media_progress.return_value = [
            {"libraryItemId": "item-1", "isFinished": True}
        ]

        result = await fetch_abs_progress(mock_client)

        assert result == [{"libraryItemId": "item-1", "isFinished": True}]
        mock_client.get_current_user_media_progress.assert_awaited_once()

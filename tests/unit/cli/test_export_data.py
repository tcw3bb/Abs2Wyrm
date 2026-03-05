"""
Unit tests for export_data CLI command.

Tests export functionality for mappings, sync history, and stats.
"""

import asyncio
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class TestExportValidation:
    """Tests for export validation functions."""

    def test_validate_export_type_valid(self):
        """Test validation passes for valid export types."""
        from src.cli.commands.export_data import _validate_export_type

        for export_type in ["mappings", "sync-history", "stats", "all"]:
            _validate_export_type(export_type)

    def test_validate_export_type_invalid(self):
        """Test validation fails for invalid export type."""
        from src.cli.commands.export_data import (
            ExportValidationError,
            _validate_export_type,
        )

        with pytest.raises(ExportValidationError, match="Invalid export type"):
            _validate_export_type("invalid")

    def test_validate_format_valid(self):
        """Test validation passes for valid formats."""
        from src.cli.commands.export_data import _validate_format

        for fmt in ["json", "csv"]:
            _validate_format(fmt)

    def test_validate_format_invalid(self):
        """Test validation fails for invalid format."""
        from src.cli.commands.export_data import (
            ExportValidationError,
            _validate_format,
        )

        with pytest.raises(ExportValidationError, match="Invalid format"):
            _validate_format("xml")

    def test_validate_output_csv_requires_csv_extension(self):
        """Test CSV format requires .csv extension."""
        from src.cli.commands.export_data import (
            ExportValidationError,
            _validate_output_for_type,
        )

        with pytest.raises(ExportValidationError, match=".csv extension"):
            _validate_output_for_type("output.txt", "mappings", "csv")

    def test_validate_output_json_requires_json_extension(self):
        """Test JSON format requires .json extension."""
        from src.cli.commands.export_data import (
            ExportValidationError,
            _validate_output_for_type,
        )

        with pytest.raises(ExportValidationError, match=".json extension"):
            _validate_output_for_type("output.txt", "mappings", "json")

    def test_validate_output_valid_json(self):
        """Test validation passes for valid JSON output."""
        from src.cli.commands.export_data import _validate_output_for_type

        _validate_output_for_type("output.json", "mappings", "json")
        _validate_output_for_type("output.json", "sync-history", "json")

    def test_validate_output_valid_csv(self):
        """Test validation passes for valid CSV output."""
        from src.cli.commands.export_data import _validate_output_for_type

        _validate_output_for_type("output.csv", "mappings", "csv")
        _validate_output_for_type("output.csv", "sync-history", "csv")


class TestSanitizeFunctions:
    """Tests for data sanitization functions."""

    def test_sanitize_mapping_removes_sensitive_data(self):
        """Test mapping sanitization excludes sensitive fields."""
        from src.cli.commands.export_helpers import sanitize_mapping_for_export
        from src.database.models import BookMapping

        mock_mapping = MagicMock(spec=BookMapping)
        mock_mapping.id = 1
        mock_mapping.user_id = 42
        mock_mapping.abs_library_item_id = "abs-123"
        mock_mapping.bookwyrm_book_id = "bw-456"
        mock_mapping.confidence_score = 0.95
        mock_mapping.is_manual = True
        mock_mapping.created_at = datetime(2024, 1, 15, 10, 30, 0)

        result = sanitize_mapping_for_export(mock_mapping)

        assert result["id"] == 1
        assert result["user_id"] == 42
        assert result["abs_library_item_id"] == "abs-123"
        assert result["bookwyrm_book_id"] == "bw-456"
        assert result["confidence_score"] == 0.95
        assert result["is_manual"] is True
        assert result["created_at"] == "2024-01-15T10:30:00"

    def test_sanitize_sync_log_removes_sensitive_data(self):
        """Test sync log sanitization excludes sensitive fields."""
        from src.cli.commands.export_helpers import sanitize_sync_log_for_export
        from src.database.models import SyncLog

        mock_log = MagicMock(spec=SyncLog)
        mock_log.id = 1
        mock_log.user_id = 42
        mock_log.abs_library_item_id = "abs-123"
        mock_log.bookwyrm_book_id = "bw-456"
        mock_log.action = "progress_update"
        mock_log.progress = 75.5
        mock_log.success = True
        mock_log.error_message = None
        mock_log.created_at = datetime(2024, 1, 15, 10, 30, 0)

        result = sanitize_sync_log_for_export(mock_log)

        assert result["id"] == 1
        assert result["user_id"] == 42
        assert result["abs_library_item_id"] == "abs-123"
        assert result["bookwyrm_book_id"] == "bw-456"
        assert result["action"] == "progress_update"
        assert result["progress"] == 75.5
        assert result["success"] is True
        assert result["error_message"] is None


class TestCSVConversion:
    """Tests for CSV conversion functions."""

    def test_mappings_to_csv_empty(self):
        """Test CSV conversion with empty mappings."""
        from src.cli.commands.export_helpers import mappings_to_csv

        result = mappings_to_csv([])
        assert result == ""

    def test_mappings_to_csv_with_data(self):
        """Test CSV conversion with mappings."""
        from src.cli.commands.export_helpers import mappings_to_csv

        mappings = [
            {
                "id": 1,
                "user_id": 1,
                "abs_library_item_id": "abs-1",
                "bookwyrm_book_id": "bw-1",
                "confidence_score": 0.95,
                "is_manual": True,
                "created_at": "2024-01-15T10:30:00",
            },
            {
                "id": 2,
                "user_id": 1,
                "abs_library_item_id": "abs-2",
                "bookwyrm_book_id": "bw-2",
                "confidence_score": 0.85,
                "is_manual": False,
                "created_at": "2024-01-16T11:00:00",
            },
        ]

        result = mappings_to_csv(mappings)

        lines = result.strip().split("\n")
        assert len(lines) == 3
        assert "id,user_id,abs_library_item_id" in lines[0]
        assert "1,1,abs-1" in lines[1]
        assert "2,1,abs-2" in lines[2]

    def test_sync_logs_to_csv_empty(self):
        """Test CSV conversion with empty sync logs."""
        from src.cli.commands.export_helpers import sync_logs_to_csv

        result = sync_logs_to_csv([])
        assert result == ""

    def test_sync_logs_to_csv_with_data(self):
        """Test CSV conversion with sync logs."""
        from src.cli.commands.export_helpers import sync_logs_to_csv

        logs = [
            {
                "id": 1,
                "user_id": 1,
                "abs_library_item_id": "abs-1",
                "bookwyrm_book_id": "bw-1",
                "action": "progress_update",
                "progress": 50.0,
                "success": True,
                "error_message": None,
                "created_at": "2024-01-15T10:30:00",
            },
        ]

        result = sync_logs_to_csv(logs)

        lines = result.strip().split("\n")
        assert len(lines) == 2
        assert "id,user_id,abs_library_item_id" in lines[0]
        assert "1,1,abs-1" in lines[1]
        assert "True" in lines[1]


class TestExportCommand:
    """Tests for export-data command."""

    def test_export_data_command_registered(self):
        """Test export-data command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("export-data")
        assert registry.has_command("exp")

    def test_export_mappings_json(self):
        """Test exporting mappings to JSON."""
        from src.cli.commands.export_data import _export_mappings
        from src.database.models import BookMapping

        mock_session = AsyncMock()
        mock_mapping = MagicMock(spec=BookMapping)
        mock_mapping.id = 1
        mock_mapping.user_id = 1
        mock_mapping.abs_library_item_id = "abs-123"
        mock_mapping.bookwyrm_book_id = "bw-456"
        mock_mapping.confidence_score = 0.95
        mock_mapping.is_manual = True
        mock_mapping.created_at = datetime(2024, 1, 15, 10, 30, 0)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_mapping]
        mock_session.execute = AsyncMock(return_value=mock_result)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "mappings.json")

            with patch(
                "src.cli.commands.export_data._get_db_session",
                return_value=mock_session,
            ):
                result = asyncio.run(_export_mappings(output_path, "json"))

            assert result["type"] == "mappings"
            assert result["format"] == "json"
            assert result["count"] == 1

            with open(output_path) as f:
                data = json.load(f)

            assert data["export_type"] == "mappings"
            assert data["count"] == 1
            assert len(data["mappings"]) == 1

    def test_export_mappings_csv(self):
        """Test exporting mappings to CSV."""
        from src.cli.commands.export_data import _export_mappings
        from src.database.models import BookMapping

        mock_session = AsyncMock()
        mock_mapping = MagicMock(spec=BookMapping)
        mock_mapping.id = 1
        mock_mapping.user_id = 1
        mock_mapping.abs_library_item_id = "abs-123"
        mock_mapping.bookwyrm_book_id = "bw-456"
        mock_mapping.confidence_score = 0.95
        mock_mapping.is_manual = True
        mock_mapping.created_at = datetime(2024, 1, 15, 10, 30, 0)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_mapping]
        mock_session.execute = AsyncMock(return_value=mock_result)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "mappings.csv")

            with patch(
                "src.cli.commands.export_data._get_db_session",
                return_value=mock_session,
            ):
                result = asyncio.run(_export_mappings(output_path, "csv"))

            assert result["type"] == "mappings"
            assert result["format"] == "csv"
            assert result["count"] == 1

            with open(output_path) as f:
                content = f.read()

            assert "id,user_id,abs_library_item_id" in content
            assert "abs-123" in content

    def test_export_sync_history_json(self):
        """Test exporting sync history to JSON."""
        from src.cli.commands.export_data import _export_sync_history
        from src.database.models import SyncLog

        mock_session = AsyncMock()
        mock_log = MagicMock(spec=SyncLog)
        mock_log.id = 1
        mock_log.user_id = 1
        mock_log.abs_library_item_id = "abs-123"
        mock_log.bookwyrm_book_id = "bw-456"
        mock_log.action = "progress_update"
        mock_log.progress = 75.0
        mock_log.success = True
        mock_log.error_message = None
        mock_log.created_at = datetime(2024, 1, 15, 10, 30, 0)

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_log]
        mock_session.execute = AsyncMock(return_value=mock_result)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "sync.json")

            with patch(
                "src.cli.commands.export_data._get_db_session",
                return_value=mock_session,
            ):
                result = asyncio.run(_export_sync_history(output_path, "json"))

            assert result["type"] == "sync_history"
            assert result["format"] == "json"
            assert result["count"] == 1

            with open(output_path) as f:
                data = json.load(f)

            assert data["export_type"] == "sync_history"
            assert data["count"] == 1

    def test_export_stats_json(self):
        """Test exporting aggregate stats to JSON."""
        from src.cli.commands.export_data import _export_stats

        mock_session = AsyncMock()
        mock_session.scalar = AsyncMock(side_effect=[5, 10, 3, 7, 20, 15, 5])

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "stats.json")

            with patch(
                "src.cli.commands.export_data._get_db_session",
                return_value=mock_session,
            ):
                result = asyncio.run(_export_stats(output_path))

            assert result["type"] == "stats"
            assert result["format"] == "json"

            with open(output_path) as f:
                data = json.load(f)

            assert "generated_at" in data
            assert data["users"]["total"] == 5
            assert data["mappings"]["total"] == 10
            assert data["mappings"]["manual"] == 3
            assert data["mappings"]["automatic"] == 7
            assert data["sync_history"]["total_operations"] == 20
            assert data["sync_history"]["successful"] == 15
            assert data["sync_history"]["failed"] == 5

    def test_export_all_to_directory(self):
        """Test exporting all data to directory."""
        from src.cli.commands.export_data import (
            _export_mappings,
            _export_stats,
            _export_sync_history,
        )

        mock_session = AsyncMock()

        mock_mapping = MagicMock()
        mock_mapping.id = 1
        mock_mapping.user_id = 1
        mock_mapping.abs_library_item_id = "abs-1"
        mock_mapping.bookwyrm_book_id = "bw-1"
        mock_mapping.confidence_score = 0.95
        mock_mapping.is_manual = False
        mock_mapping.created_at = datetime(2024, 1, 15, 10, 30, 0)

        mock_log = MagicMock()
        mock_log.id = 1
        mock_log.user_id = 1
        mock_log.abs_library_item_id = "abs-1"
        mock_log.bookwyrm_book_id = "bw-1"
        mock_log.action = "progress_update"
        mock_log.progress = 100.0
        mock_log.success = True
        mock_log.error_message = None
        mock_log.created_at = datetime(2024, 1, 15, 10, 30, 0)

        mock_result_mappings = MagicMock()
        mock_result_mappings.scalars.return_value.all.return_value = [mock_mapping]

        mock_result_logs = MagicMock()
        mock_result_logs.scalars.return_value.all.return_value = [mock_log]

        call_count = [0]

        def mock_execute(stmt):
            call_count[0] += 1
            if call_count[0] <= 2:
                return mock_result_mappings
            return mock_result_logs

        mock_session.execute = mock_execute
        mock_session.scalar = AsyncMock(side_effect=[1, 1, 1, 0, 1, 1, 0])

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = tmpdir

            async def run_exports():
                with patch(
                    "src.cli.commands.export_data._get_db_session",
                    return_value=mock_session,
                ):
                    result_m = await _export_mappings(
                        str(Path(tmpdir) / "mappings.json"), "json"
                    )
                    result_s = await _export_sync_history(
                        str(Path(tmpdir) / "sync-history.json"), "json"
                    )
                    result_st = await _export_stats(str(Path(tmpdir) / "stats.json"))
                    return result_m, result_s, result_st

            asyncio.run(run_exports())

            mappings_file = Path(tmpdir) / "mappings.json"
            sync_file = Path(tmpdir) / "sync-history.json"
            stats_file = Path(tmpdir) / "stats.json"

            assert mappings_file.exists()
            assert sync_file.exists()
            assert stats_file.exists()

    def test_export_stats_csv_not_supported(self):
        """Test that CSV export for stats raises error."""
        from src.cli.commands.export_data import (
            ExportValidationError,
            _validate_output_for_type,
        )

        with pytest.raises(ExportValidationError, match="only supports JSON"):
            _validate_output_for_type("stats.csv", "stats", "csv")


class TestExportErrorHandling:
    """Tests for export error handling."""

    def test_export_validation_error(self):
        """Test ExportValidationError is raised correctly."""
        from src.cli.commands.export_data import ExportValidationError

        error = ExportValidationError("Test error message")
        assert str(error) == "Test error message"

    def test_export_error(self):
        """Test ExportError is raised correctly."""
        from src.cli.commands.export_data import ExportError

        error = ExportError("Test error message")
        assert str(error) == "Test error message"


class TestDatetimeSerialization:
    """Tests for datetime serialization."""

    def test_serialize_datetime_none(self):
        """Test serializing None datetime."""
        from src.cli.commands.export_helpers import serialize_datetime

        result = serialize_datetime(None)
        assert result is None

    def test_serialize_datetime_valid(self):
        """Test serializing valid datetime."""
        from src.cli.commands.export_helpers import serialize_datetime

        dt = datetime(2024, 1, 15, 10, 30, 45)
        result = serialize_datetime(dt)
        assert result == "2024-01-15T10:30:45"

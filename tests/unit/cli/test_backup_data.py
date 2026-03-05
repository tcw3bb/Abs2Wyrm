"""
Unit tests for backup_data.py.

Tests backup creation, retention cleanup, scheduled execution, and verification.
"""

import os
import sqlite3
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import pytest


class TestBackupFilename:
    """Tests for backup filename generation."""

    def test_generate_backup_filename_format(self):
        """Test backup filename follows expected format."""
        from src.cli.commands.backup_data import _generate_backup_filename

        filename = _generate_backup_filename()
        assert filename.startswith("abs2wyrm_backup_")
        assert filename.endswith(".db")
        assert "_" in filename

    def test_generate_backup_filename_unique(self):
        """Test generated filenames are unique."""
        from src.cli.commands.backup_data import _generate_backup_filename

        filenames = [_generate_backup_filename() for _ in range(10)]
        assert len(filenames) == len(set(filenames))


class TestBackupIntegrity:
    """Tests for backup verification."""

    def test_verify_sqlite_backup_valid(self):
        """Test verification passes for valid SQLite database."""
        from src.cli.commands.backup_data import _verify_sqlite_backup

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                conn = sqlite3.connect(str(db_path))
                conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
                conn.execute("INSERT INTO test (id) VALUES (1)")
                conn.close()

                result = _verify_sqlite_backup(db_path)
                assert result is True
            finally:
                db_path.unlink()

    def test_verify_sqlite_backup_invalid(self):
        """Test verification fails for corrupted database."""
        from src.cli.commands.backup_data import _verify_sqlite_backup

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                with open(db_path, "w") as f:
                    f.write("not a valid sqlite database")

                result = _verify_sqlite_backup(db_path)
                assert result is False
            finally:
                db_path.unlink()


class TestRetentionCleanup:
    """Tests for backup retention cleanup."""

    def test_cleanup_old_backups(self):
        """Test removing backups older than retention period."""
        from src.cli.commands.backup_data import (
            _cleanup_old_backups,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)

            old_backup = backup_dir / "abs2wyrm_backup_20200101_120000.db"
            old_backup.touch()
            old_time = time.time() - (10 * 24 * 60 * 60)
            os.utime(old_backup, (old_time, old_time))

            new_backup = backup_dir / "abs2wyrm_backup_20240101_120000.db"
            new_backup.touch()

            removed = _cleanup_old_backups(backup_dir, retention_days=7)

            assert removed == 1
            assert not old_backup.exists()
            assert new_backup.exists()

    def test_cleanup_preserves_recent_backups(self):
        """Test that recent backups are not removed."""
        from src.cli.commands.backup_data import _cleanup_old_backups

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)

            for i in range(5):
                backup = backup_dir / f"abs2wyrm_backup_2024010{i}_120000.db"
                backup.touch()

            removed = _cleanup_old_backups(backup_dir, retention_days=7)

            assert removed == 0
            assert len(list(backup_dir.glob("*.db"))) == 5

    def test_cleanup_nonexistent_directory(self):
        """Test cleanup handles nonexistent directory."""
        from src.cli.commands.backup_data import _cleanup_old_backups

        backup_dir = Path("/nonexistent/backup/dir")
        removed = _cleanup_old_backups(backup_dir, retention_days=7)
        assert removed == 0


class TestBackupCreation:
    """Tests for backup creation."""

    @pytest.fixture
    def temp_database(self):
        """Create a temporary test database."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
            conn.execute("INSERT INTO books (title) VALUES ('Test Book')")
            conn.commit()
            conn.close()
            yield db_path
            if db_path.exists():
                db_path.unlink()

    def test_create_backup_success(self, temp_database):
        """Test successful backup creation."""
        from src.cli.commands.backup_data import _create_backup

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)

            with patch(
                "src.cli.commands.backup_data._get_database_path",
                return_value=temp_database,
            ):
                backup_path = _create_backup(backup_dir, dry_run=False)

            assert backup_path is not None
            assert backup_path.exists()
            assert backup_path.name.startswith("abs2wyrm_backup_")

            conn = sqlite3.connect(str(backup_path))
            cursor = conn.cursor()
            cursor.execute("SELECT title FROM books")
            result = cursor.fetchone()
            conn.close()

            assert result[0] == "Test Book"

    def test_create_backup_dry_run(self, temp_database):
        """Test dry run mode does not create backup."""
        from src.cli.commands.backup_data import _create_backup

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)

            with patch(
                "src.cli.commands.backup_data._get_database_path",
                return_value=temp_database,
            ):
                backup_path = _create_backup(backup_dir, dry_run=True)

            assert backup_path is None

    def test_create_backup_nonexistent_db(self):
        """Test backup creation fails for nonexistent database."""
        from src.cli.commands.backup_data import _create_backup

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)
            nonexistent_db = Path("/nonexistent/database.db")

            with patch(
                "src.cli.commands.backup_data._get_database_path",
                return_value=nonexistent_db,
            ):
                backup_path = _create_backup(backup_dir, dry_run=False)

            assert backup_path is None


class TestGetDatabasePath:
    """Tests for database path extraction."""

    def test_get_database_path_default(self):
        """Test default database path from environment."""
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with patch.dict(os.environ, {"DATABASE_PATH": ""}, clear=False):
                with patch("os.getenv", side_effect=lambda k, d=None: d):
                    from src.cli.commands.backup_data import _get_database_path

                    path = _get_database_path()
                    assert "sync.db" in str(path)

    def test_get_database_path_from_url(self):
        """Test extracting path from DATABASE_URL."""
        with patch.dict(
            os.environ, {"DATABASE_URL": "sqlite+aiosqlite:///custom/path.db"}
        ):
            from src.cli.commands.backup_data import _get_database_path

            path = _get_database_path()
            assert str(path) == "custom/path.db"


class TestScheduleIntervals:
    """Tests for schedule interval configuration."""

    def test_schedule_intervals_valid(self):
        """Test valid schedule intervals are defined."""
        from src.cli.commands.backup_data import _schedule_intervals

        assert _schedule_intervals["hourly"] == 3600
        assert _schedule_intervals["daily"] == 86400
        assert _schedule_intervals["weekly"] == 604800

    def test_schedule_intervals_invalid(self):
        """Test invalid schedule returns None."""
        from src.cli.commands.backup_data import _schedule_intervals

        result = _schedule_intervals.get("invalid")
        assert result is None


class TestArgumentParsing:
    """Tests for command-line argument parsing."""

    def test_default_args(self):
        """Test default argument values."""
        from src.cli.commands.backup_data import _parse_args

        with patch("sys.argv", ["backup-data"]):
            args = _parse_args([])

        assert args.output == "./data/backups"
        assert args.retention_days == 7
        assert args.schedule is None

    def test_custom_retention_days(self):
        """Test custom retention days argument."""
        from src.cli.commands.backup_data import _parse_args

        with patch("sys.argv", ["backup-data", "--retention-days", "30"]):
            args = _parse_args([])

        assert args.retention_days == 30

    def test_schedule_option(self):
        """Test schedule option argument."""
        from src.cli.commands.backup_data import _parse_args

        with patch("sys.argv", ["backup-data", "--schedule", "daily"]):
            args = _parse_args([])

        assert args.schedule == "daily"

"""
Unit tests for restore_data.py.

Tests restore operations, integrity verification, safety backup, and confirmation prompts.
"""

import os
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest


class TestBackupIntegrityVerification:
    """Tests for backup file verification."""

    def test_verify_backup_integrity_valid(self):
        """Test verification passes for valid backup."""
        from src.cli.commands.restore_data import _verify_backup_integrity

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                conn = sqlite3.connect(str(db_path))
                conn.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
                conn.execute("INSERT INTO books (title) VALUES ('Test Book')")
                conn.commit()
                conn.close()

                result = _verify_backup_integrity(db_path)
                assert result is True
            finally:
                db_path.unlink()

    def test_verify_backup_integrity_nonexistent(self):
        """Test verification fails for nonexistent file."""
        from src.cli.commands.restore_data import _verify_backup_integrity

        nonexistent = Path("/nonexistent/backup.db")
        result = _verify_backup_integrity(nonexistent)
        assert result is False

    def test_verify_backup_integrity_empty(self):
        """Test verification fails for empty file."""
        from src.cli.commands.restore_data import _verify_backup_integrity

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                result = _verify_backup_integrity(db_path)
                assert result is False
            finally:
                db_path.unlink()


class TestDatabaseIntegrity:
    """Tests for current database integrity verification."""

    def test_verify_sqlite_integrity_valid(self):
        """Test integrity check passes for valid database."""
        from src.cli.commands.restore_data import _verify_sqlite_integrity

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                conn = sqlite3.connect(str(db_path))
                conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
                conn.close()

                result = _verify_sqlite_integrity(db_path)
                assert result is True
            finally:
                db_path.unlink()

    def test_verify_sqlite_integrity_corrupted(self):
        """Test integrity check fails for corrupted database."""
        from src.cli.commands.restore_data import _verify_sqlite_integrity

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            try:
                with open(db_path, "w") as f:
                    f.write("corrupted data")

                result = _verify_sqlite_integrity(db_path)
                assert result is False
            finally:
                db_path.unlink()


class TestSafetyBackup:
    """Tests for safety backup creation."""

    def test_create_safety_backup_existing_db(self):
        """Test safety backup created for existing database."""
        from src.cli.commands.restore_data import _create_safety_backup

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = Path(f.name)
            conn = sqlite3.connect(str(db_path))
            conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
            conn.close()

            try:
                safety_path = _create_safety_backup(db_path)
                assert safety_path is not None
                assert safety_path.exists()
                assert "pre_restore_backup_" in safety_path.name
                safety_path.unlink()
            finally:
                db_path.unlink()

    def test_create_safety_backup_nonexistent_db(self):
        """Test safety backup returns None for nonexistent database."""
        from src.cli.commands.restore_data import _create_safety_backup

        nonexistent = Path("/nonexistent/database.db")
        safety_path = _create_safety_backup(nonexistent)
        assert safety_path is None


class TestRestoreDatabase:
    """Tests for database restore operations."""

    @pytest.fixture
    def valid_backup(self):
        """Create a valid backup file."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            backup_path = Path(f.name)
            conn = sqlite3.connect(str(backup_path))
            conn.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
            conn.execute("INSERT INTO books (title) VALUES ('Restored Book')")
            conn.commit()
            conn.close()
            yield backup_path
            if backup_path.exists():
                backup_path.unlink()

    def test_restore_database_success(self, valid_backup):
        """Test successful database restore."""
        from src.cli.commands.restore_data import _restore_database

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "restored.db"

            result = _restore_database(valid_backup, db_path, force=True)

            assert result is True
            assert db_path.exists()

            conn = sqlite3.connect(str(db_path))
            cursor = conn.cursor()
            cursor.execute("SELECT title FROM books")
            result = cursor.fetchone()
            conn.close()

            assert result[0] == "Restored Book"

    def test_restore_database_invalid_backup(self):
        """Test restore fails with invalid backup."""
        from src.cli.commands.restore_data import _restore_database

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as invalid_backup:
            invalid = Path(invalid_backup.name)
            invalid.write_text("invalid")

            with tempfile.TemporaryDirectory() as tmpdir:
                db_path = Path(tmpdir) / "restored.db"

                result = _restore_database(invalid, db_path, force=True)

                assert result is False

            invalid.unlink()


class TestListBackups:
    """Tests for backup listing."""

    def test_list_backups_empty(self):
        """Test listing backups in empty directory."""
        from src.cli.commands.restore_data import _list_backups

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)
            backups = _list_backups(backup_dir)
            assert backups == []

    def test_list_backups_with_files(self):
        """Test listing backups with files present."""
        from src.cli.commands.restore_data import _list_backups

        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir)

            (backup_dir / "abs2wyrm_backup_20240101_120000.db").touch()
            (backup_dir / "abs2wyrm_backup_20240102_120000.db").touch()
            (backup_dir / "other_file.txt").touch()

            backups = _list_backups(backup_dir)

            assert len(backups) == 2
            assert all("abs2wyrm_backup_" in b["name"] for b in backups)

    def test_list_backups_nonexistent_dir(self):
        """Test listing backups in nonexistent directory."""
        from src.cli.commands.restore_data import _list_backups

        nonexistent = Path("/nonexistent/backup/dir")
        backups = _list_backups(nonexistent)
        assert backups == []


class TestArgumentParsing:
    """Tests for command-line argument parsing."""

    def test_default_args(self):
        """Test default argument values."""
        from src.cli.commands.restore_data import _parse_args

        with patch("sys.argv", ["restore-data"]):
            args = _parse_args([])

        assert args.backup_dir == "./data/backups"
        assert args.list is False
        assert args.safety_backup is True
        assert args.force is False

    def test_list_option(self):
        """Test list backups option."""
        from src.cli.commands.restore_data import _parse_args

        with patch("sys.argv", ["restore-data", "--list"]):
            args = _parse_args([])

        assert args.list is True

    def test_force_option(self):
        """Test force option."""
        from src.cli.commands.restore_data import _parse_args

        with patch("sys.argv", ["restore-data", "--force"]):
            args = _parse_args([])

        assert args.force is True

    def test_verify_only_option(self):
        """Test verify-only option."""
        from src.cli.commands.restore_data import _parse_args

        with patch("sys.argv", ["restore-data", "--verify-only"]):
            args = _parse_args([])

        assert args.verify_only is True


class TestGetDatabasePath:
    """Tests for database path extraction."""

    def test_get_database_path_from_url(self):
        """Test extracting path from DATABASE_URL."""
        with patch.dict(
            os.environ, {"DATABASE_URL": "sqlite+aiosqlite:///custom/path.db"}
        ):
            from src.cli.commands.restore_data import _get_database_path

            path = _get_database_path()
            assert str(path) == "custom/path.db"

    def test_get_database_path_default(self):
        """Test default database path."""
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("DATABASE_URL", None)
            os.environ.pop("DATABASE_PATH", None)
            with patch("os.getenv", return_value=None):
                from importlib import reload

                import src.cli.commands.restore_data as rd

                reload(rd)
                path = rd._get_database_path()
                assert "sync.db" in str(path)


class TestConfirmationPrompt:
    """Tests for user confirmation prompts."""

    def test_restore_requires_confirmation(self, tmp_path):
        """Test restore requires explicit confirmation."""
        from src.cli.commands.restore_data import _restore_database

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            backup_path = Path(f.name)
            conn = sqlite3.connect(str(backup_path))
            conn.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
            conn.close()

            try:
                db_path = tmp_path / "test.db"

                with patch("builtins.input", return_value="no"):
                    result = _restore_database(backup_path, db_path, force=False)

                    assert result is False
                    assert not db_path.exists()
            finally:
                backup_path.unlink()

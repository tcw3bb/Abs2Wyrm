"""
Unit tests for CLI entrypoint.

Tests command registration, parsing, and execution.
"""

import os
import tempfile
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


class TestCommandRegistry:
    """Tests for CommandRegistry."""

    def test_register_command(self):
        """Test registering a command."""
        from src.cli.registry import CommandRegistry

        registry = CommandRegistry()

        @registry.command("test", "Test command")
        def test_cmd(args: Namespace) -> int:
            return 0

        assert registry.has_command("test")
        assert registry._commands["test"] is test_cmd

    def test_register_command_with_alias(self):
        """Test registering a command with aliases."""
        from src.cli.registry import CommandRegistry

        registry = CommandRegistry()

        @registry.command("test", "Test command", aliases=["t"])
        def test_cmd(args: Namespace) -> int:
            return 0

        assert registry.has_command("test")
        assert registry.has_command("t")
        assert registry._commands["test"] is registry._commands["t"]

    def test_run_unknown_command(self):
        """Test running an unknown command returns error."""
        from src.cli.registry import CommandRegistry

        registry = CommandRegistry()
        result = registry.run(["unknown"])
        assert result == 1

    def test_run_with_args(self):
        """Test running command with arguments."""
        from src.cli.registry import CommandRegistry

        registry = CommandRegistry()

        @registry.command("echo", "Echo arguments")
        def echo_cmd(args: Namespace) -> int:
            return args.value

        parser = registry.add_parser("echo", "Echo arguments")
        parser.add_argument("value", type=int)

        result = registry.run(["echo", "42"])
        assert result == 42


class TestCLIContext:
    """Tests for CLIContext."""

    def test_context_creation(self):
        """Test creating CLI context."""
        from src.cli.context import CLIContext
        from src.config.settings import Settings

        settings = Settings(
            abs_url="http://localhost:8080",
            bookwyrm_domain="localhost",
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        context = CLIContext(settings=settings, verbose=True, dry_run=True)

        assert context.settings is settings
        assert context.verbose is True
        assert context.dry_run is True
        assert context.is_dry_run() is True

    def test_output_path(self):
        """Test output path in context."""
        from src.cli.context import CLIContext
        from src.config.settings import Settings

        settings = Settings(
            abs_url="http://localhost:8080",
            bookwyrm_domain="localhost",
            encryption_key=TEST_ENCRYPTION_KEY,
        )
        context = CLIContext(settings=settings, output_path="/tmp/output.json")

        assert context.get_output_path() == "/tmp/output.json"


class TestIOUtils:
    """Tests for IO utilities."""

    def test_validate_output_path_empty(self):
        """Test validation fails for empty path."""
        from src.cli.io_utils import PathValidationError, validate_output_path

        with pytest.raises(PathValidationError, match="cannot be empty"):
            validate_output_path("")

    def test_validate_output_path_traversal(self):
        """Test validation fails for directory traversal."""
        from src.cli.io_utils import PathValidationError, validate_output_path

        with pytest.raises(PathValidationError, match="directory traversal"):
            validate_output_path("../etc/passwd")

    def test_validate_output_path_null_byte(self):
        """Test validation fails for null byte."""
        from src.cli.io_utils import PathValidationError, validate_output_path

        with pytest.raises(PathValidationError, match="null byte"):
            validate_output_path("/path/with\x00null")

    def test_validate_output_path_valid(self):
        """Test validation passes for valid path."""
        from src.cli.io_utils import validate_output_path

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "output.json")
            result = validate_output_path(path)
            assert result == Path(path).resolve()

    def test_atomic_write(self):
        """Test atomic file write."""
        from src.cli.io_utils import atomic_write

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.txt")
            atomic_write("test content", path)

            with open(path) as f:
                assert f.read() == "test content"

    def test_atomic_write_bytes(self):
        """Test atomic file write with bytes."""
        from src.cli.io_utils import atomic_write

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.bin")
            atomic_write(b"\x00\x01\x02", path)

            with open(path, "rb") as f:
                assert f.read() == b"\x00\x01\x02"

    def test_atomic_write_json(self):
        """Test atomic JSON write."""
        from src.cli.io_utils import atomic_write_json

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.json")
            data = {"key": "value", "number": 42}
            atomic_write_json(data, path)

            import json

            with open(path) as f:
                assert json.load(f) == data

    def test_read_file_safely(self):
        """Test safe file reading."""
        from src.cli.io_utils import read_file_safely

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "test.txt")
            with open(path, "w") as f:
                f.write("test content")

            content = read_file_safely(path)
            assert content == "test content"

    def test_read_file_safely_nonexistent(self):
        """Test safe file reading fails for nonexistent file."""
        from src.cli.io_utils import PathValidationError, read_file_safely

        with pytest.raises(PathValidationError, match="does not exist"):
            read_file_safely("/nonexistent/file.txt")

    def test_ensure_directory(self):
        """Test directory creation."""
        from src.cli.io_utils import ensure_directory

        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "nested", "dir", "test")
            result = ensure_directory(path)

            assert result.exists()
            assert result.is_dir()


class TestCLIEntrypoint:
    """Tests for CLI entrypoint."""

    def test_cli_import_all_books_command(self):
        """Test import-all-books command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("import-all-books")
        assert registry.has_command("import")
        assert registry.has_command("sync")

    def test_cli_export_command(self):
        """Test export command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("export")
        assert registry.has_command("dump")

    def test_cli_backup_command(self):
        """Test backup command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("backup")
        assert registry.has_command("bak")

    def test_cli_restore_command(self):
        """Test restore command is registered."""
        from src.cli import get_registry

        registry = get_registry()
        assert registry.has_command("restore")
        assert registry.has_command("rest")

    def test_cli_help_output(self):
        """Test CLI help displays available commands."""
        from src.cli import get_registry

        registry = get_registry()
        parser = registry.get_parser()

        with tempfile.NamedTemporaryFile(mode="w+", delete=False) as f:
            try:
                with patch("sys.stdout", f):
                    try:
                        parser.parse_args(["--help"])
                    except SystemExit:
                        pass

                f.seek(0)
                help_output = f.read()

                assert "import-all-books" in help_output or "import" in help_output
            finally:
                os.unlink(f.name)

    def test_cli_parser_parses_alias_options(self):
        """Test parser keeps alias and option compatibility."""
        from src.cli import get_registry

        parser = get_registry().get_parser()
        parsed = parser.parse_args(["dump", "--type", "stats", "--format", "json"])

        assert parsed.type == "stats"
        assert parsed.format == "json"
        assert parsed.output == "export.json"


class TestContextError:
    """Tests for context error classes."""

    def test_settings_not_loaded_error(self):
        """Test SettingsNotLoadedError."""
        from src.cli.context import SettingsNotLoadedError

        error = SettingsNotLoadedError()
        assert "Settings not loaded" in str(error)

    def test_database_not_available_error(self):
        """Test DatabaseNotAvailableError."""
        from src.cli.context import DatabaseNotAvailableError

        error = DatabaseNotAvailableError()
        assert "Database" in str(error)

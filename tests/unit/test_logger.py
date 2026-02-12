"""
Unit tests for logger module.
"""

import json
import logging
import tempfile
from pathlib import Path

from src.utils.logger import (
    JSONFormatter,
    add_context,
    clear_context,
    get_logger,
    setup_logging,
)


def test_setup_logging_console_only():
    """Test logging setup with console handler only."""
    setup_logging(log_level="INFO", log_file=None, json_format=False)

    logger = get_logger("test")
    assert logger.level == logging.NOTSET  # Uses root logger level
    root = logging.getLogger()
    assert root.level == logging.INFO


def test_setup_logging_with_file():
    """Test logging setup with file handler."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "test.log"
        setup_logging(log_level="DEBUG", log_file=str(log_file), json_format=False)

        logger = get_logger("test")
        logger.debug("Test message")

        assert log_file.exists()
        content = log_file.read_text()
        assert "Test message" in content


def test_json_formatter():
    """Test JSON log formatter."""
    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=10,
        msg="Test message",
        args=(),
        exc_info=None,
    )

    result = formatter.format(record)
    data = json.loads(result)

    assert data["level"] == "INFO"
    assert data["logger"] == "test"
    assert data["message"] == "Test message"
    assert "timestamp" in data


def test_json_formatter_with_context():
    """Test JSON formatter includes context."""
    add_context(request_id="123", user_id=42)

    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=10,
        msg="Test message",
        args=(),
        exc_info=None,
    )

    result = formatter.format(record)
    data = json.loads(result)

    assert "context" in data
    assert data["context"]["request_id"] == "123"
    assert data["context"]["user_id"] == 42

    clear_context()


def test_add_context():
    """Test adding context to logging."""
    add_context(request_id="abc123")
    add_context(user_id=99)

    # Context should accumulate
    from src.utils.logger import _log_context

    ctx = _log_context.get()
    assert ctx["request_id"] == "abc123"
    assert ctx["user_id"] == 99

    clear_context()


def test_clear_context():
    """Test clearing logging context."""
    add_context(request_id="test")
    from src.utils.logger import _log_context

    assert len(_log_context.get()) > 0

    clear_context()
    assert len(_log_context.get()) == 0


def test_log_rotation():
    """Test log file rotation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "rotation.log"

        # Setup with very small max size
        setup_logging(
            log_level="INFO",
            log_file=str(log_file),
            log_max_bytes=200,
            log_backup_count=2,
            json_format=False,
        )

        logger = get_logger("test")

        # Write enough logs to trigger rotation
        for i in range(50):
            logger.info(f"Test log message {i} with extra text to increase size")

        # Check that rotation occurred
        rotated_files = list(Path(tmpdir).glob("rotation.log*"))
        assert len(rotated_files) > 1  # Should have rotation.log and backups


def test_json_format_setting():
    """Test JSON format configuration."""
    with tempfile.TemporaryDirectory() as tmpdir:
        log_file = Path(tmpdir) / "json.log"
        setup_logging(log_level="INFO", log_file=str(log_file), json_format=True)

        logger = get_logger("test")
        logger.info("JSON test message")

        content = log_file.read_text()
        # Should be valid JSON
        for line in content.strip().split("\n"):
            if line:
                data = json.loads(line)
                assert "timestamp" in data
                assert "level" in data


def test_get_logger():
    """Test getting logger instance."""
    logger = get_logger("my_module")
    assert isinstance(logger, logging.Logger)
    assert logger.name == "my_module"

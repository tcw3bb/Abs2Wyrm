"""
Logging configuration and utilities.

Provides structured logging with console and file handlers, log rotation,
and support for both text and JSON formats.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from .sanitizing_handler import wrap_handler_with_sanitizer

# Context variable for request-scoped logging context
_log_context: ContextVar[dict[str, Any] | None] = ContextVar(
    "log_context", default=None
)


class JSONFormatter(logging.Formatter):
    """
    JSON log formatter for structured logging.

    Outputs logs in JSON format with timestamp, level, message, and context.
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record as JSON.

        Args:
            record: Log record to format.

        Returns:
            JSON-formatted log string.
        """
        log_data: dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add context from ContextVar
        context = _log_context.get()
        if context:
            log_data["context"] = context

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Add extra fields from record
        for key, value in record.__dict__.items():
            if key not in [
                "name",
                "msg",
                "args",
                "created",
                "filename",
                "funcName",
                "levelname",
                "levelno",
                "lineno",
                "module",
                "msecs",
                "message",
                "pathname",
                "process",
                "processName",
                "relativeCreated",
                "thread",
                "threadName",
                "exc_info",
                "exc_text",
                "stack_info",
            ]:
                log_data[key] = value

        return json.dumps(log_data)


class ContextFormatter(logging.Formatter):
    """
    Text formatter that includes context from ContextVar.

    Enhances standard text logging with request ID and other context.
    """

    def format(self, record: logging.LogRecord) -> str:
        """
        Format log record with context.

        Args:
            record: Log record to format.

        Returns:
            Formatted log string with context.
        """
        # Add context to record
        context = _log_context.get()
        if context:
            context_str = " ".join(f"{k}={v}" for k, v in context.items())
            record.msg = f"[{context_str}] {record.msg}"

        return super().format(record)


def setup_logging(
    log_level: str = "INFO",
    log_file: str | None = None,
    log_max_bytes: int = 10485760,
    log_backup_count: int = 5,
    json_format: bool = False,
) -> None:
    """
    Setup logging configuration.

    Configures console and optional file handlers with rotation.

    Args:
        log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
        log_file: Path to log file (None for console only).
        log_max_bytes: Maximum log file size in bytes before rotation.
        log_backup_count: Number of backup log files to keep.
        json_format: Use JSON format instead of text.
    """
    # Get root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))

    # Remove existing handlers
    root_logger.handlers.clear()

    # Create formatter
    formatter: JSONFormatter | ContextFormatter
    if json_format:
        formatter = JSONFormatter()
    else:
        formatter = ContextFormatter(
            fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    # Console handler (wrapped with sanitizer)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, log_level.upper()))
    console_handler.setFormatter(formatter)

    # Wrap console handler with sanitizer
    sanitized_console_handler = wrap_handler_with_sanitizer(console_handler)
    root_logger.addHandler(sanitized_console_handler)

    # File handler with rotation (wrapped with sanitizer)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=log_max_bytes,
            backupCount=log_backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(getattr(logging, log_level.upper()))
        file_handler.setFormatter(formatter)

        # Wrap file handler with sanitizer
        sanitized_file_handler = wrap_handler_with_sanitizer(file_handler)
        root_logger.addHandler(sanitized_file_handler)

    # Log startup message
    logger = logging.getLogger(__name__)
    logger.info(
        f"Logging initialized: level={log_level}, "
        f"file={log_file or 'console-only'}, "
        f"format={'json' if json_format else 'text'}"
    )


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name (usually __name__).

    Returns:
        Logger instance.
    """
    return logging.getLogger(name)


def add_context(**kwargs: Any) -> None:
    """
    Add context to current request for logging.

    Context is stored in ContextVar and included in all log messages
    within the current async context.

    Args:
        **kwargs: Key-value pairs to add to context.

    Example:
        add_context(request_id="abc123", user_id=42)
    """
    current_context = _log_context.get()
    current_context = {} if current_context is None else current_context.copy()
    current_context.update(kwargs)
    _log_context.set(current_context)


def clear_context() -> None:
    """
    Clear logging context for current request.

    Should be called at end of request handling.
    """
    _log_context.set({})

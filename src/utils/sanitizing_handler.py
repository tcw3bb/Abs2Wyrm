"""
Custom logging handler that sanitizes log messages before output.

Integrates with Python's logging system to automatically remove sensitive
data from all log messages.
"""

import logging
from typing import Any

from .log_sanitizer import sanitize_exception_message, sanitize_log_message


class SanitizingHandler(logging.Handler):
    """
    Logging handler that sanitizes messages before passing to target handler.

    Wraps another handler and sanitizes all log records before delegating.
    This ensures sensitive data is never written to log files or console.

    Example:
        >>> import logging
        >>> from logging.handlers import RotatingFileHandler
        >>>
        >>> # Create file handler
        >>> file_handler = RotatingFileHandler('app.log')
        >>>
        >>> # Wrap with sanitizing handler
        >>> sanitizing_handler = SanitizingHandler(file_handler)
        >>>
        >>> # Add to logger
        >>> logger = logging.getLogger(__name__)
        >>> logger.addHandler(sanitizing_handler)
        >>>
        >>> # This will be sanitized automatically
        >>> logger.info("Login with password=secret123")
        >>> # Logs: "Login with password=**REDACTED**"
    """

    def __init__(
        self,
        target_handler: logging.Handler,
        level: int = logging.NOTSET,
    ):
        """
        Initialize sanitizing handler.

        Args:
            target_handler: Handler to delegate to after sanitization.
            level: Logging level (default: NOTSET).
        """
        super().__init__(level)
        self.target_handler = target_handler

        # Copy formatter from target handler if present
        if target_handler.formatter:
            self.setFormatter(target_handler.formatter)

    def emit(self, record: logging.LogRecord) -> None:
        """
        Emit log record after sanitization.

        Sanitizes the record message and exception info before delegating
        to the target handler.

        Args:
            record: Log record to emit.
        """
        try:
            # Create a copy of the record to avoid modifying original
            sanitized_record = logging.makeLogRecord(record.__dict__)

            # Sanitize message
            if sanitized_record.msg:
                if isinstance(sanitized_record.msg, str):
                    sanitized_record.msg = sanitize_log_message(sanitized_record.msg)

            # Sanitize args (for % formatting)
            if sanitized_record.args:
                if isinstance(sanitized_record.args, dict):
                    # Dict args (%(key)s formatting)
                    sanitized_args: dict[Any, Any] = {}
                    for key, value in sanitized_record.args.items():
                        if isinstance(value, str):
                            sanitized_args[key] = sanitize_log_message(value)
                        else:
                            sanitized_args[key] = value
                    sanitized_record.args = sanitized_args
                elif isinstance(sanitized_record.args, tuple):
                    # Tuple args (%s formatting)
                    sanitized_list: list[Any] = []
                    for arg in sanitized_record.args:
                        if isinstance(arg, str):
                            sanitized_list.append(sanitize_log_message(arg))
                        else:
                            sanitized_list.append(arg)
                    sanitized_record.args = tuple(sanitized_list)

            # Sanitize exception info
            if sanitized_record.exc_info:
                exc_type, exc_value, exc_traceback = sanitized_record.exc_info
                if exc_value:
                    # Create new exception with sanitized message
                    sanitized_exc = type(exc_value)(
                        sanitize_exception_message(exc_value)  # type: ignore[arg-type]
                    )
                    sanitized_record.exc_info = (exc_type, sanitized_exc, exc_traceback)  # type: ignore[assignment]

            # Sanitize exception text if already formatted
            if sanitized_record.exc_text:
                sanitized_record.exc_text = sanitize_log_message(
                    sanitized_record.exc_text
                )

            # Delegate to target handler
            self.target_handler.emit(sanitized_record)

        except Exception:
            # Handle errors in sanitization itself
            self.handleError(record)

    def setFormatter(self, fmt: logging.Formatter | None) -> None:
        """
        Set formatter for both this handler and target handler.

        Args:
            fmt: Formatter to use.
        """
        super().setFormatter(fmt)
        if self.target_handler:
            self.target_handler.setFormatter(fmt)

    def setLevel(self, level: int | str) -> None:
        """
        Set logging level for both this handler and target handler.

        Args:
            level: Logging level.
        """
        super().setLevel(level)
        if self.target_handler:
            self.target_handler.setLevel(level)

    def close(self) -> None:
        """Close both this handler and target handler."""
        super().close()
        if self.target_handler:
            self.target_handler.close()


def wrap_handler_with_sanitizer(handler: logging.Handler) -> SanitizingHandler:
    """
    Wrap an existing handler with a sanitizing handler.

    Args:
        handler: Handler to wrap.

    Returns:
        SanitizingHandler wrapping the provided handler.

    Example:
        >>> file_handler = logging.FileHandler('app.log')
        >>> sanitized_handler = wrap_handler_with_sanitizer(file_handler)
    """
    return SanitizingHandler(handler, level=handler.level)

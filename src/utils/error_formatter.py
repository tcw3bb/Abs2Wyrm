"""
Error message sanitization utilities.

Prevents information disclosure by sanitizing error messages in production
while preserving detailed error information for development and logging.
"""

import logging
import os
import re
from typing import Any

logger = logging.getLogger(__name__)


def _is_dev_mode() -> bool:
    """
    Check if application is running in development mode.

    Returns:
        True if DEV_MODE environment variable is set to "true", False otherwise.
    """
    return os.getenv("DEV_MODE", "false").lower() == "true"


def sanitize_error_message(
    exc: Exception,
    request_path: str,
    request_method: str,
    request_id: str | None = None,
) -> dict[str, Any]:
    """
    Sanitize error message based on environment mode.

    Logs full exception details server-side and returns sanitized response
    to client. In production, returns generic error message. In development,
    returns detailed error information.

    Args:
        exc: Exception that was raised.
        request_path: Path of the request that caused the error.
        request_method: HTTP method of the request.
        request_id: Optional request ID for correlation.

    Returns:
        Dictionary containing sanitized error response with keys:
        - error: Error type/category
        - message: Error message (generic in production, detailed in dev)
        - path: Request path
        - request_id: Request ID if provided
    """
    # Log full exception details server-side
    log_context = {
        "request_path": request_path,
        "request_method": request_method,
        "request_id": request_id,
        "exception_type": type(exc).__name__,
    }
    logger.exception(
        f"Unhandled exception in {request_method} {request_path}: {str(exc)}",
        extra=log_context,
    )

    # Build response
    response = {
        "error": "Internal server error",
        "path": request_path,
    }

    if request_id:
        response["request_id"] = request_id

    # Return detailed message in dev mode, generic message in production
    if _is_dev_mode():
        response["message"] = str(exc)
        response["exception_type"] = type(exc).__name__
    else:
        response["message"] = "An unexpected error occurred"

    return response


def sanitize_validation_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Sanitize Pydantic validation errors.

    Removes internal file paths and sensitive information from validation
    error messages while preserving useful validation feedback.

    Args:
        errors: List of Pydantic validation error dictionaries.

    Returns:
        List of sanitized validation error dictionaries.
    """
    sanitized = []

    for error in errors:
        sanitized_error = error.copy()

        # Remove internal file paths from error messages
        if "msg" in sanitized_error:
            msg = sanitized_error["msg"]
            # Remove file paths like "/home/user/project/src/..."
            msg = re.sub(r"/[^\s]+/src/[^\s]+", "[internal path]", msg)
            # Remove absolute paths
            msg = re.sub(r"/[^\s]+\.py", "[file]", msg)
            sanitized_error["msg"] = msg

        # Remove ctx if it contains file paths or internal details in production
        if "ctx" in sanitized_error and not _is_dev_mode():
            ctx = sanitized_error["ctx"]
            if isinstance(ctx, dict):
                # Filter out potentially sensitive context keys
                sanitized_ctx = {
                    k: v
                    for k, v in ctx.items()
                    if k not in ["error", "reason", "class_name"]
                }
                if sanitized_ctx:
                    sanitized_error["ctx"] = sanitized_ctx
                else:
                    del sanitized_error["ctx"]

        sanitized.append(sanitized_error)

    return sanitized

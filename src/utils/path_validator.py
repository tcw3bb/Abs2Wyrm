"""
Database path validation to prevent directory traversal attacks.

Ensures database files are only created in allowed directories.
"""

import os
from pathlib import Path


class PathValidationError(ValueError):
    """Raised when path validation fails."""


def validate_database_path(path: str, allowed_base_dir: str | None = None) -> str:
    """
    Validate database path to prevent directory traversal attacks.

    Args:
        path: Database file path to validate.
        allowed_base_dir: Base directory where databases are allowed.
                         Defaults to /data/ or ./data/ in dev.

    Returns:
        Normalized absolute path if valid.

    Raises:
        PathValidationError: If path is invalid or outside allowed directory.

    Example:
        >>> validate_database_path("./data/sync.db")
        '/home/user/project/data/sync.db'

        >>> validate_database_path("../../etc/passwd")
        PathValidationError: Path contains directory traversal sequence
    """
    if not path:
        raise PathValidationError("Database path cannot be empty")

    # Allow special SQLite in-memory database
    if path == ":memory:":
        return path

    # Check for null bytes (path traversal attack vector)
    if "\x00" in path:
        raise PathValidationError("Path contains null byte")

    # Check for obvious traversal sequences before normalization
    if ".." in path:
        raise PathValidationError("Path contains directory traversal sequence (..)")

    # Normalize path to resolve any symlinks or relative components
    # For absolute paths, use absolute() instead of resolve() to avoid CWD issues
    try:
        path_obj = Path(path)
        if path_obj.is_absolute():
            # For absolute paths, normalize without resolving (keeps the path absolute)
            normalized_path = path_obj.absolute()
        else:
            # For relative paths, resolve to get absolute path
            normalized_path = path_obj.resolve()
    except (OSError, RuntimeError) as e:
        raise PathValidationError(f"Failed to resolve path: {e}") from e

    # Determine allowed base directory
    if allowed_base_dir is None:
        # Default to /data/ for production, ./data for development
        allowed_base_dir = "/data" if os.path.exists("/data") else "./data"

    try:
        allowed_base = Path(allowed_base_dir).resolve()
    except (OSError, RuntimeError) as e:
        raise PathValidationError(f"Failed to resolve base directory: {e}") from e

    # Check if normalized path is within allowed directory
    try:
        normalized_path.relative_to(allowed_base)
    except ValueError as e:
        raise PathValidationError(
            f"Path '{path}' is outside allowed directory '{allowed_base}'. "
            f"Resolved to '{normalized_path}'"
        ) from e

    # Additional security checks
    path_str = str(normalized_path)

    # Block paths to sensitive system directories
    sensitive_dirs = [
        "/etc",
        "/proc",
        "/sys",
        "/dev",
        "/root",
        "/boot",
        "/var/run",
    ]
    for sensitive_dir in sensitive_dirs:
        if path_str.startswith(sensitive_dir):
            raise PathValidationError(
                f"Access to system directory '{sensitive_dir}' is not allowed"
            )

    return path_str


def validate_log_path(path: str) -> str:
    """
    Validate log file path.

    Similar to database path validation but allows /var/log and /data/logs.

    Args:
        path: Log file path to validate.

    Returns:
        Normalized absolute path if valid.

    Raises:
        PathValidationError: If path is invalid.
    """
    if not path:
        raise PathValidationError("Log path cannot be empty")

    # Check for null bytes
    if "\x00" in path:
        raise PathValidationError("Path contains null byte")

    # Check for traversal sequences
    if ".." in path:
        raise PathValidationError("Path contains directory traversal sequence (..)")

    # Normalize path
    try:
        normalized_path = Path(path).resolve()
    except (OSError, RuntimeError) as e:
        raise PathValidationError(f"Failed to resolve path: {e}") from e

    path_str = str(normalized_path)

    # Allow specific log directories
    allowed_log_prefixes = ["/data/logs", "/var/log", "./data/logs", "./logs"]

    # Check if path starts with any allowed prefix
    is_allowed = False
    for prefix in allowed_log_prefixes:
        try:
            prefix_path = Path(prefix).resolve()
            normalized_path.relative_to(prefix_path)
            is_allowed = True
            break
        except ValueError:
            continue

    if not is_allowed:
        raise PathValidationError(
            f"Log path '{path}' is not in an allowed log directory. "
            f"Allowed: {allowed_log_prefixes}"
        )

    return path_str

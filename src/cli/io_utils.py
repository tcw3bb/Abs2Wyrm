"""
Safe IO helpers for CLI commands.

Provides utilities for output path validation and atomic file writes.
"""

import logging
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class PathValidationError(ValueError):
    """Raised when path validation fails."""


def validate_output_path(
    path: str,
    allowed_base_dirs: list[str] | None = None,
    must_exist: bool = False,
    must_be_dir: bool = False,
    must_be_file: bool = False,
) -> Path:
    """
    Validate output path for CLI commands.

    Args:
        path: Path to validate.
        allowed_base_dirs: List of allowed base directories.
                          Defaults to ["/data", "./data", "."].
        must_exist: If True, path must exist.
        must_be_dir: If True, path must be a directory.
        must_be_file: If True, path must be a file.

    Returns:
        Validated Path object.

    Raises:
        PathValidationError: If path is invalid.
    """
    if not path:
        raise PathValidationError("Output path cannot be empty")

    if "\x00" in path:
        raise PathValidationError("Path contains null byte")

    if ".." in path:
        raise PathValidationError("Path contains directory traversal sequence (..)")

    try:
        path_obj = Path(path)
    except Exception as e:
        raise PathValidationError(f"Invalid path: {e}") from e

    if path_obj.is_absolute():
        normalized = path_obj.absolute()
    else:
        normalized = path_obj.resolve()

    if must_exist and not normalized.exists():
        raise PathValidationError(f"Path does not exist: {path}")

    normalized_str = str(normalized)

    if allowed_base_dirs is None:
        allowed_base_dirs = ["/data", "./data", ".", "/tmp", tempfile.gettempdir()]

    is_allowed = False
    for base_dir in allowed_base_dirs:
        try:
            base = Path(base_dir).resolve()
            normalized.relative_to(base)
            is_allowed = True
            break
        except ValueError:
            continue

    if not is_allowed:
        raise PathValidationError(
            f"Path '{path}' is not in an allowed directory. "
            f"Allowed: {allowed_base_dirs}"
        )

    sensitive_dirs = ["/etc", "/proc", "/sys", "/dev", "/root", "/boot"]
    for sensitive in sensitive_dirs:
        if normalized_str.startswith(sensitive):
            raise PathValidationError(
                f"Access to system directory '{sensitive}' is not allowed"
            )

    if must_be_dir and normalized.exists() and not normalized.is_dir():
        raise PathValidationError(f"Path is not a directory: {path}")

    if must_be_file and normalized.exists() and not normalized.is_file():
        raise PathValidationError(f"Path is not a file: {path}")

    return normalized


def atomic_write(
    data: str | bytes,
    path: str,
    encoding: str = "utf-8",
    create_dirs: bool = True,
) -> None:
    """
    Atomically write data to a file.

    Writes to a temp file first, then renames to target path.
    This ensures the target file is never in a partial state.

    Args:
        data: Data to write (str or bytes).
        path: Target file path.
        encoding: Encoding for string data.
        create_dirs: If True, create parent directories.

    Raises:
        PathValidationError: If path validation fails.
        IOError: If write fails.
    """
    validated_path = validate_output_path(path)

    parent_dir = validated_path.parent
    if create_dirs:
        parent_dir.mkdir(parents=True, exist_ok=True)
    elif not parent_dir.exists():
        raise OSError(f"Parent directory does not exist: {parent_dir}")

    try:
        fd, temp_path = tempfile.mkstemp(
            dir=str(parent_dir),
            prefix=f".{validated_path.name}.",
            suffix=".tmp",
        )
        try:
            os.close(fd)
            if isinstance(data, str):
                with open(temp_path, "w", encoding=encoding) as f:
                    f.write(data)
            else:
                with open(temp_path, "wb") as f:
                    f.write(data)

            os.replace(temp_path, str(validated_path))
            logger.debug(f"Atomically wrote to {path}")
        except Exception:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise
    except Exception as e:
        raise OSError(f"Failed to write to {path}: {e}") from e


def atomic_write_json(data: dict[str, Any], path: str, indent: int = 2) -> None:
    """
    Atomically write JSON data to a file.

    Args:
        data: Dictionary to write as JSON.
        path: Target file path.
        indent: JSON indentation.

    Raises:
        PathValidationError: If path validation fails.
        IOError: If write fails.
    """
    import json

    json_str = json.dumps(data, indent=indent, ensure_ascii=False)
    atomic_write(json_str, path)


def safe_copy(src: str, dst: str, create_dirs: bool = True) -> None:
    """
    Safely copy a file with validation.

    Args:
        src: Source file path.
        dst: Destination file path.
        create_dirs: If True, create parent directories.

    Raises:
        PathValidationError: If paths are invalid.
        IOError: If copy fails.
    """
    src_path = validate_output_path(src, must_exist=True, must_be_file=True)
    dst_path = validate_output_path(dst)

    if create_dirs:
        dst_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        shutil.copy2(str(src_path), str(dst_path))
        logger.debug(f"Copied {src} to {dst}")
    except Exception as e:
        raise OSError(f"Failed to copy {src} to {dst}: {e}") from e


def read_file_safely(path: str, encoding: str = "utf-8") -> str:
    """
    Safely read a file with validation.

    Args:
        path: File path to read.
        encoding: File encoding.

    Returns:
        File contents.

    Raises:
        PathValidationError: If path is invalid.
        IOError: If read fails.
    """
    validated_path = validate_output_path(path, must_exist=True, must_be_file=True)

    try:
        with open(validated_path, encoding=encoding) as f:
            return f.read()
    except Exception as e:
        raise OSError(f"Failed to read {path}: {e}") from e


def ensure_directory(path: str) -> Path:
    """
    Ensure a directory exists.

    Args:
        path: Directory path.

    Returns:
        Validated Path object.

    Raises:
        PathValidationError: If path is invalid or cannot be created.
    """
    validated = validate_output_path(path)
    try:
        validated.mkdir(parents=True, exist_ok=True)
        return validated
    except Exception as e:
        raise PathValidationError(f"Failed to create directory {path}: {e}") from e

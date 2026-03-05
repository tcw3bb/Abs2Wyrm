"""
Configuration validators for Settings fields.

Contains all field validation logic extracted from Settings class.
Each function validates a specific setting and returns the validated value.
"""

import os
from pathlib import Path
from typing import Any


def validate_log_level(v: str) -> str:
    """Validate log level is a valid logging level."""
    valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    v_upper = v.upper()
    if v_upper not in valid_levels:
        raise ValueError(f"Invalid log level: {v}. Must be one of {valid_levels}")
    return v_upper


def validate_abs_url(v: str) -> str:
    """Validate ABS URL format."""
    if not v:
        raise ValueError("ABS_URL cannot be empty")
    if v.endswith("/"):
        v = v.rstrip("/")
    if not v.startswith(("http://", "https://")):
        raise ValueError("ABS_URL must start with http:// or https://")
    return v


def validate_bookwyrm_domain(v: str) -> str:
    """Validate BookWyrm domain format."""
    if not v:
        raise ValueError("BOOKWYRM_DOMAIN cannot be empty")
    if v.startswith(("http://", "https://")):
        raise ValueError("BOOKWYRM_DOMAIN should not include http:// or https://")
    if v.endswith("/"):
        v = v.rstrip("/")
    return v


def validate_encryption_key(v: str, info: Any) -> str:
    """
    Validate encryption key is a valid Fernet key.

    If encryption_key_file is specified, loads key from file instead.
    """
    # Check if encryption_key_file is specified.
    # NOTE: encryption_key may be validated before encryption_key_file depending
    # on field order, so fall back to environment lookup for Settings usage.
    key_file = info.data.get("encryption_key_file") or os.getenv("ENCRYPTION_KEY_FILE")
    if key_file:
        try:
            # Validate path for directory traversal
            if "\x00" in key_file:
                raise ValueError("Encryption key file path contains null byte")
            if ".." in key_file:
                raise ValueError(
                    "Encryption key file path contains directory traversal sequence (..)"
                )

            key_path = Path(key_file)
            if not key_path.exists():
                raise ValueError(f"Encryption key file not found: {key_file}")

            # Read key from file
            key_bytes = key_path.read_bytes().strip()
            if not key_bytes:
                raise ValueError(f"Encryption key file is empty: {key_file}")

            v = key_bytes.decode("utf-8")
        except Exception as e:
            raise ValueError(f"Failed to load encryption key from file: {e}") from e

    # Validate key is not placeholder
    if not v or v == "your-fernet-encryption-key-here":
        raise ValueError(
            "ENCRYPTION_KEY must be set. Generate with: python scripts/generate_key.py"
        )

    # Validate key format
    from cryptography.fernet import Fernet

    try:
        Fernet(v.encode())
    except Exception as e:
        raise ValueError(f"Invalid encryption key format: {e}") from e
    return v


def validate_ntfy_url(v: str | None) -> str | None:
    """Validate ntfy URL if provided."""
    if v and not v.startswith(("http://", "https://")):
        raise ValueError("NTFY_URL must start with http:// or https://")
    return v


def validate_webhook_url(v: str | None) -> str | None:
    """Validate webhook URL if provided."""
    if v and not v.startswith(("http://", "https://")):
        raise ValueError("WEBHOOK_URL must start with http:// or https://")
    return v


def validate_cors_origins(v: str) -> str:
    """Validate CORS origins - reject wildcards for security."""
    if not v:
        raise ValueError("CORS_ALLOWED_ORIGINS cannot be empty")

    origins = [origin.strip() for origin in v.split(",")]

    # Reject wildcard origins when credentials are enabled
    for origin in origins:
        if origin == "*":
            raise ValueError(
                "CORS wildcard origin '*' is not allowed with credentials "
                "enabled. Specify explicit origins (e.g., "
                "'http://localhost:3000,https://app.example.com')"
            )
        # Validate origin format
        if not origin.startswith(("http://", "https://")):
            raise ValueError(
                f"Invalid CORS origin '{origin}': must start with http:// or https://"
            )

    return v


def validate_database_url(v: str) -> str:
    """Validate database URL and path."""
    if not v:
        raise ValueError("DATABASE_URL cannot be empty")

    # Validate SQLite database paths
    if "sqlite" in v.lower():
        # Extract path from URL
        # sqlite:///relative/path.db or sqlite:////absolute/path.db
        if ":///" in v:
            # Get everything after sqlite+aiosqlite:// or sqlite://
            parts = v.split("://", 1)
            if len(parts) == 2:
                # Remove leading slashes to get actual path
                path_part = parts[1]
                # For sqlite:////absolute/path, we get //absolute/path
                # For sqlite:///relative/path, we get /relative/path
                if path_part.startswith("//"):
                    # Absolute path (4 slashes total: sqlite:////path)
                    db_path = path_part[1:]  # Remove one slash to get /path
                elif path_part.startswith("/"):
                    # Relative path (3 slashes total: sqlite:///path)
                    db_path = path_part[1:]  # Remove slash to get relative path
                else:
                    db_path = path_part

                # Validate path for security
                from src.utils.path_validator import (
                    PathValidationError,
                    validate_database_path,
                )

                try:
                    # Allow ./data/ for development, /data/ for production
                    validate_database_path(db_path)
                except PathValidationError as e:
                    raise ValueError(f"Invalid database path: {e}") from e

    return v


def validate_ntfy_priority(v: str) -> str:
    """Validate ntfy priority is one of the allowed values."""
    valid_priorities = ["default", "min", "low", "high", "urgent"]
    if v not in valid_priorities:
        raise ValueError(
            f"Invalid ntfy priority: {v}. Must be one of {valid_priorities}"
        )
    return v


def validate_ntfy_server_url(v: str) -> str:
    """Validate ntfy server URL format."""
    if not v:
        raise ValueError("NTFY_SERVER_URL cannot be empty")
    if v.endswith("/"):
        v = v.rstrip("/")
    if not v.startswith(("http://", "https://")):
        raise ValueError("NTFY_SERVER_URL must start with http:// or https://")
    return v


def validate_public_base_url(v: str | None) -> str | None:
    """Validate public base URL if provided."""
    if v is None or v == "":
        return None
    normalized = v.rstrip("/")
    if not normalized.startswith(("http://", "https://")):
        raise ValueError("PUBLIC_BASE_URL must start with http:// or https://")
    return normalized


def validate_book_create_approval_mode(v: str) -> str:
    """Validate book create approval mode."""
    allowed = {"none", "ntfy"}
    normalized = v.strip().lower()
    if normalized not in allowed:
        raise ValueError(f"BOOK_CREATE_APPROVAL_MODE must be one of {sorted(allowed)}")
    return normalized

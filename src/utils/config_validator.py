"""
Configuration validation utilities for startup checks.

Validates security-critical configuration settings at application startup
to catch misconfigurations early.
"""

import logging
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


class ConfigValidationError(Exception):
    """Raised when configuration validation fails."""


def validate_config(settings: Any) -> list[str]:
    """
    Validate configuration settings at startup.

    Checks for security misconfigurations and returns list of errors/warnings.

    Args:
        settings: Settings instance to validate.

    Returns:
        List of error messages. Empty list if all validations pass.

    Example:
        >>> from src.config import get_settings
        >>> settings = get_settings()
        >>> errors = validate_config(settings)
        >>> if errors:
        ...     for error in errors:
        ...         print(f"Config error: {error}")
    """
    errors: list[str] = []

    # Validate encryption key
    errors.extend(_validate_encryption_key(settings))

    # Validate database path
    errors.extend(_validate_database_path(settings))

    # Validate CORS origins
    errors.extend(_validate_cors_origins(settings))

    # Validate session timeout
    errors.extend(_validate_session_timeout(settings))

    # Validate rate limits
    errors.extend(_validate_rate_limits(settings))

    # Validate development mode
    errors.extend(_validate_dev_mode(settings))

    # Validate log configuration
    errors.extend(_validate_log_config(settings))

    # Validate URL configurations
    errors.extend(_validate_urls(settings))

    return errors


def _validate_encryption_key(settings: Any) -> list[str]:
    """Validate encryption key configuration."""
    errors: list[str] = []

    # Check if encryption key is default/example value
    if hasattr(settings, "encryption_key"):
        key = settings.encryption_key

        # Check for example/placeholder values
        example_values = [
            "your-fernet-encryption-key-here",
            "changeme",
            "example",
            "test",
            "demo",
        ]
        if any(example in key.lower() for example in example_values):
            errors.append(
                "CRITICAL: Encryption key appears to be a placeholder value. "
                "Generate a secure key with: python scripts/generate_key.py"
            )

        # Validate key format
        try:
            Fernet(key.encode())
        except Exception as e:
            errors.append(f"CRITICAL: Invalid Fernet encryption key format: {e}")

        # Warn if key is short (Fernet keys should be 44 characters base64)
        if len(key) < 40:
            errors.append(
                "WARNING: Encryption key appears too short. "
                "Fernet keys should be 44 characters (base64)."
            )

    return errors


def _validate_database_path(settings: Any) -> list[str]:
    """Validate database path configuration."""
    errors: list[str] = []

    if hasattr(settings, "database_url"):
        db_url = settings.database_url

        # Check for SQLite databases
        if "sqlite" in db_url:
            # Extract path from URL
            if ":///" in db_url:
                db_path = db_url.split("///")[1]

                # Check if path contains directory traversal
                if ".." in db_path:
                    errors.append(
                        "CRITICAL: Database path contains directory traversal sequence (..)"
                    )

                # Check if database directory exists and is writable
                try:
                    db_file = Path(db_path)
                    db_dir = db_file.parent

                    if not db_dir.exists():
                        logger.warning(
                            f"Database directory does not exist: {db_dir}. "
                            "Will attempt to create on first use."
                        )
                    elif not os.access(db_dir, os.W_OK):
                        errors.append(
                            f"CRITICAL: Database directory is not writable: {db_dir}"
                        )
                except Exception as e:
                    errors.append(f"WARNING: Could not validate database path: {e}")

    return errors


def _validate_cors_origins(settings: Any) -> list[str]:
    """Validate CORS origin configuration."""
    errors: list[str] = []

    if hasattr(settings, "cors_allowed_origins"):
        origins = settings.cors_allowed_origins

        # Check for wildcard origins (security risk with credentials)
        if "*" in origins:
            errors.append(
                "CRITICAL: CORS wildcard origin '*' is not allowed. "
                "Specify explicit origins for security."
            )

        # Parse origins
        origin_list = [o.strip() for o in origins.split(",")]

        # Check each origin
        for origin in origin_list:
            if origin and not origin.startswith(("http://", "https://")):
                errors.append(
                    f"WARNING: CORS origin '{origin}' does not start with http:// or https://"
                )

    return errors


def _validate_session_timeout(settings: Any) -> list[str]:
    """Validate session timeout configuration."""
    errors: list[str] = []

    if hasattr(settings, "session_timeout_hours"):
        timeout = settings.session_timeout_hours

        # Check if timeout is reasonable (1-168 hours / 7 days)
        if timeout < 1:
            errors.append(
                "WARNING: Session timeout is less than 1 hour. "
                "This may cause frequent logouts."
            )
        elif timeout > 168:
            errors.append(
                "WARNING: Session timeout is more than 7 days. "
                "This may pose a security risk if sessions are compromised."
            )

    return errors


def _validate_rate_limits(settings: Any) -> list[str]:
    """Validate rate limit configuration."""
    errors: list[str] = []

    rate_limit_fields = [
        "rate_limit_public",
        "rate_limit_registration",
        "rate_limit_auth_read",
        "rate_limit_auth_write",
        "rate_limit_admin",
    ]

    for field in rate_limit_fields:
        if hasattr(settings, field):
            limit_str = getattr(settings, field)

            # Parse rate limit (e.g., "100/minute")
            try:
                if "/" not in limit_str:
                    errors.append(
                        f"WARNING: Invalid rate limit format for {field}: '{limit_str}'. "
                        "Expected format: 'N/unit' (e.g., '100/minute')"
                    )
                    continue

                count_str, unit = limit_str.split("/", 1)
                count = int(count_str)

                if count <= 0:
                    errors.append(
                        f"WARNING: Rate limit for {field} must be positive, got: {count}"
                    )

                valid_units = ["second", "minute", "hour", "day"]
                if unit not in valid_units:
                    errors.append(
                        f"WARNING: Invalid rate limit unit for {field}: '{unit}'. "
                        f"Valid units: {', '.join(valid_units)}"
                    )

            except ValueError:
                errors.append(
                    f"WARNING: Could not parse rate limit for {field}: '{limit_str}'"
                )

    return errors


def _validate_dev_mode(settings: Any) -> list[str]:
    """Validate development mode configuration."""
    errors: list[str] = []

    if hasattr(settings, "dev_mode"):
        dev_mode = settings.dev_mode

        # Check if dev mode is enabled in production
        if dev_mode:
            # Check for production indicators
            is_production = any(
                [
                    os.getenv("ENVIRONMENT", "").lower() == "production",
                    os.getenv("ENV", "").lower() == "prod",
                    os.getenv("STAGE", "").lower() == "production",
                ]
            )

            if is_production:
                errors.append(
                    "CRITICAL: Development mode (DEV_MODE=true) should not be enabled in production!"
                )
            else:
                logger.warning(
                    "Development mode is enabled. "
                    "This should only be used in development environments."
                )

    return errors


def _validate_log_config(settings: Any) -> list[str]:
    """Validate logging configuration."""
    errors: list[str] = []

    if hasattr(settings, "log_file"):
        log_file = settings.log_file

        if log_file:
            # Check if log directory exists
            try:
                log_path = Path(log_file)
                log_dir = log_path.parent

                if not log_dir.exists():
                    logger.warning(
                        f"Log directory does not exist: {log_dir}. "
                        "Will attempt to create on first use."
                    )
                elif not os.access(log_dir, os.W_OK):
                    errors.append(f"WARNING: Log directory is not writable: {log_dir}")

            except Exception as e:
                errors.append(f"WARNING: Could not validate log path: {e}")

    return errors


def _validate_urls(settings: Any) -> list[str]:
    """Validate URL configurations."""
    errors: list[str] = []

    # Validate ABS URL
    if hasattr(settings, "abs_url"):
        abs_url = settings.abs_url
        if not abs_url.startswith(("http://", "https://")):
            errors.append(
                f"WARNING: ABS_URL should start with http:// or https://, got: {abs_url}"
            )

    # Validate BookWyrm domain
    if hasattr(settings, "bookwyrm_domain"):
        bookwyrm_domain = settings.bookwyrm_domain
        if bookwyrm_domain.startswith(("http://", "https://")):
            errors.append(
                "WARNING: BOOKWYRM_DOMAIN should not include protocol (http:// or https://)"
            )

    # Validate webhook URL
    if hasattr(settings, "webhook_url") and settings.webhook_url:
        webhook_url = settings.webhook_url
        if not webhook_url.startswith(("http://", "https://")):
            errors.append("WARNING: WEBHOOK_URL should start with http:// or https://")

    # Validate public base URL
    if hasattr(settings, "public_base_url") and settings.public_base_url:
        public_base_url = settings.public_base_url
        if not public_base_url.startswith(("http://", "https://")):
            errors.append(
                "WARNING: PUBLIC_BASE_URL should start with http:// or https://"
            )

    return errors


def validate_and_log_errors(settings: Any, fail_on_error: bool = True) -> None:
    """
    Validate configuration and log errors.

    Args:
        settings: Settings instance to validate.
        fail_on_error: If True, raise ConfigValidationError on critical errors.
                      If False, only log errors.

    Raises:
        ConfigValidationError: If fail_on_error=True and critical errors found.
    """
    errors = validate_config(settings)

    if not errors:
        logger.info("Configuration validation passed")
        return

    # Separate critical errors from warnings
    critical_errors = [e for e in errors if e.startswith("CRITICAL:")]
    warnings = [e for e in errors if e.startswith("WARNING:")]

    # Log all errors
    for error in critical_errors:
        logger.error(error)

    for warning in warnings:
        logger.warning(warning)

    # Fail if critical errors and fail_on_error is True
    if critical_errors and fail_on_error:
        raise ConfigValidationError(
            f"Configuration validation failed with {len(critical_errors)} critical error(s). "
            "See logs for details."
        )

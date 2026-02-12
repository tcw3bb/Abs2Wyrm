"""
Configuration module using Pydantic Settings.

Loads configuration from environment variables with validation.
All settings are type-checked and validated at startup.
"""

import logging
from pathlib import Path
from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Audiobookshelf Configuration
    abs_url: str = Field(
        ...,
        description="URL of Audiobookshelf instance (no trailing slash)",
        examples=["http://audiobookshelf:8080"],
    )

    # BookWyrm Configuration
    bookwyrm_domain: str = Field(
        ...,
        description="Domain of BookWyrm instance (no https://, no trailing slash)",
        examples=["bookwyrm.example.com"],
    )

    # Security Configuration
    encryption_key: str = Field(
        ...,
        description="Fernet encryption key for sensitive data",
        min_length=32,
    )

    encryption_key_file: Optional[str] = Field(
        default=None,
        description="Path to file containing encryption key (overrides encryption_key)",
    )

    legacy_encryption_keys: Optional[str] = Field(
        default=None,
        description="Comma-separated list of old encryption keys for rotation support",
    )

    # Database Configuration
    database_url: str = Field(
        default="sqlite+aiosqlite:///data/sync.db",
        description="SQLAlchemy database URL",
    )

    # Sync Settings
    auto_add_books: bool = Field(
        default=True,
        description="Automatically add books to BookWyrm when detected",
    )

    pause_detection_minutes: int = Field(
        default=2,
        ge=1,
        le=60,
        description="Minutes of inactivity before considering listening paused",
    )

    min_progress_change: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Minimum progress change percentage to trigger sync",
    )

    min_sync_interval_seconds: int = Field(
        default=60,
        ge=10,
        le=3600,
        description="Minimum seconds between sync operations for same book",
    )

    # Book Matching Settings
    auto_match_threshold: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
        description="Confidence threshold for automatic book matching",
    )

    manual_review_threshold: float = Field(
        default=0.80,
        ge=0.0,
        le=1.0,
        description="Confidence threshold for manual review",
    )

    # Rate Limiting
    bookwyrm_max_requests_per_minute: int = Field(
        default=30,
        ge=1,
        le=300,
        description="Maximum API requests to BookWyrm per minute",
    )

    # Retry Settings
    max_retry_attempts: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Maximum retry attempts for failed operations",
    )

    retry_base_delay: float = Field(
        default=1.0,
        ge=0.1,
        le=60.0,
        description="Base delay in seconds for exponential backoff",
    )

    retry_backoff_exponent: float = Field(
        default=2.0,
        ge=1.0,
        le=5.0,
        description="Exponential backoff multiplier",
    )

    # Monitoring & Notifications
    enable_ntfy: bool = Field(
        default=False,
        description="Enable ntfy notifications",
    )

    ntfy_url: Optional[str] = Field(
        default=None,
        description="ntfy topic URL for notifications",
    )

    enable_webhooks: bool = Field(
        default=False,
        description="Enable webhook notifications",
    )

    webhook_url: Optional[str] = Field(
        default=None,
        description="Webhook URL to POST events to",
    )

    webhook_retry_attempts: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Webhook retry attempts",
    )

    # Prometheus Metrics
    enable_metrics: bool = Field(
        default=True,
        description="Enable Prometheus metrics endpoint",
    )

    metrics_path: str = Field(
        default="/metrics",
        description="Metrics endpoint path",
    )

    # Logging Configuration
    log_level: str = Field(
        default="INFO",
        description="Log level",
    )

    log_file: Optional[str] = Field(
        default="/data/logs/sync.log",
        description="Log file path (empty = console only)",
    )

    log_max_bytes: int = Field(
        default=10485760,  # 10MB
        ge=1024,
        description="Maximum log file size in bytes",
    )

    log_backup_count: int = Field(
        default=5,
        ge=0,
        le=100,
        description="Number of backup log files to keep",
    )

    log_json_format: bool = Field(
        default=False,
        description="Enable JSON structured logging",
    )

    # Application Settings
    host: str = Field(
        default="0.0.0.0",
        description="FastAPI host to bind to",
    )

    port: int = Field(
        default=8000,
        ge=1,
        le=65535,
        description="FastAPI port to listen on",
    )

    workers: int = Field(
        default=1,
        ge=1,
        le=16,
        description="Number of worker processes",
    )

    dev_mode: bool = Field(
        default=False,
        description="Enable development mode with hot reload",
    )

    dry_run: bool = Field(
        default=False,
        description="Dry run mode - don't actually sync to BookWyrm",
    )

    # CORS Configuration
    cors_allowed_origins: str = Field(
        default="http://localhost:3000,http://localhost:8080",
        description="Comma-separated list of allowed CORS origins (no wildcards)",
    )

    cors_allow_credentials: bool = Field(
        default=True,
        description="Allow credentials in CORS requests",
    )

    # Session Settings
    session_timeout_seconds: int = Field(
        default=86400,  # 24 hours
        ge=3600,
        description="Session timeout in seconds",
    )

    connection_timeout_seconds: int = Field(
        default=30,
        ge=5,
        le=300,
        description="Connection timeout in seconds for HTTP requests",
    )

    ws_reconnect_delay_seconds: int = Field(
        default=5,
        ge=1,
        le=60,
        description="WebSocket reconnect delay in seconds",
    )

    ws_max_reconnect_attempts: int = Field(
        default=0,
        ge=0,
        description="Maximum WebSocket reconnect attempts (0 = infinite)",
    )

    # Security Headers
    security_headers_enabled: bool = Field(
        default=True,
        description="Enable security headers middleware",
    )

    hsts_enabled: bool = Field(
        default=True,
        description="Enable HSTS (Strict-Transport-Security) header (HTTPS only)",
    )

    hsts_max_age: int = Field(
        default=31536000,  # 1 year
        ge=0,
        description="HSTS max age in seconds (1 year = 31536000)",
    )

    csp_enabled: bool = Field(
        default=True,
        description="Enable Content Security Policy header",
    )

    # Rate Limiting Configuration
    rate_limit_enabled: bool = Field(
        default=True,
        description="Enable rate limiting",
    )

    rate_limit_public: str = Field(
        default="200/minute",
        description="Rate limit for public endpoints",
    )

    rate_limit_registration: str = Field(
        default="5/hour",
        description="Rate limit for user registration",
    )

    rate_limit_auth_read: str = Field(
        default="100/minute",
        description="Rate limit for authenticated reads",
    )

    rate_limit_auth_write: str = Field(
        default="60/minute",
        description="Rate limit for authenticated writes",
    )

    rate_limit_admin: str = Field(
        default="30/minute",
        description="Rate limit for admin operations",
    )

    # Session Management
    session_timeout_hours: int = Field(
        default=24,
        ge=1,
        le=168,
        description="Session timeout in hours (default: 24 hours, max: 7 days)",
    )

    session_cleanup_interval_minutes: int = Field(
        default=60,
        ge=5,
        le=1440,
        description="Cleanup interval for expired sessions in minutes (default: 60 minutes)",
    )

    # Request Size Limits
    max_request_size_mb: int = Field(
        default=10,
        ge=1,
        le=100,
        description="Maximum request size in megabytes",
    )

    # Database Timeouts
    db_query_timeout_seconds: int = Field(
        default=30,
        ge=5,
        le=300,
        description="Database query timeout in seconds",
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        """Validate log level is a valid logging level."""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in valid_levels:
            raise ValueError(f"Invalid log level: {v}. Must be one of {valid_levels}")
        return v_upper

    @field_validator("abs_url")
    @classmethod
    def validate_abs_url(cls, v: str) -> str:
        """Validate ABS URL format."""
        if not v:
            raise ValueError("ABS_URL cannot be empty")
        if v.endswith("/"):
            v = v.rstrip("/")
        if not v.startswith(("http://", "https://")):
            raise ValueError("ABS_URL must start with http:// or https://")
        return v

    @field_validator("bookwyrm_domain")
    @classmethod
    def validate_bookwyrm_domain(cls, v: str) -> str:
        """Validate BookWyrm domain format."""
        if not v:
            raise ValueError("BOOKWYRM_DOMAIN cannot be empty")
        if v.startswith(("http://", "https://")):
            raise ValueError("BOOKWYRM_DOMAIN should not include http:// or https://")
        if v.endswith("/"):
            v = v.rstrip("/")
        return v

    @field_validator("encryption_key")
    @classmethod
    def validate_encryption_key(cls, v: str, info) -> str:
        """
        Validate encryption key is a valid Fernet key.

        If encryption_key_file is specified, loads key from file instead.
        """
        # Check if encryption_key_file is specified
        if info.data.get("encryption_key_file"):
            key_file = info.data["encryption_key_file"]
            try:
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
                "ENCRYPTION_KEY must be set. Generate with: "
                "python scripts/generate_key.py"
            )

        # Validate key format
        from cryptography.fernet import Fernet

        try:
            Fernet(v.encode())
        except Exception as e:
            raise ValueError(f"Invalid encryption key format: {e}") from e
        return v

    @field_validator("ntfy_url")
    @classmethod
    def validate_ntfy_url(cls, v: Optional[str]) -> Optional[str]:
        """Validate ntfy URL if provided."""
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("NTFY_URL must start with http:// or https://")
        return v

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, v: Optional[str]) -> Optional[str]:
        """Validate webhook URL if provided."""
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("WEBHOOK_URL must start with http:// or https://")
        return v

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, v: str) -> str:
        """Validate CORS origins - reject wildcards for security."""
        if not v:
            raise ValueError("CORS_ALLOWED_ORIGINS cannot be empty")

        origins = [origin.strip() for origin in v.split(",")]

        # Reject wildcard origins when credentials are enabled
        for origin in origins:
            if origin == "*":
                raise ValueError(
                    "CORS wildcard origin '*' is not allowed with credentials enabled. "
                    "Specify explicit origins (e.g., 'http://localhost:3000,https://app.example.com')"
                )
            # Validate origin format
            if not origin.startswith(("http://", "https://")):
                raise ValueError(
                    f"Invalid CORS origin '{origin}': must start with http:// or https://"
                )

        return v

    @property
    def bookwyrm_base_url(self) -> str:
        """Get full BookWyrm base URL with https://."""
        return f"https://{self.bookwyrm_domain}"

    @property
    def log_level_int(self) -> int:
        """Get log level as integer for logging module."""
        level: int = getattr(logging, self.log_level)
        return level

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Validate database URL and path."""
        if not v:
            raise ValueError("DATABASE_URL cannot be empty")

        # Validate SQLite database paths
        if "sqlite" in v.lower():
            # Extract path from URL
            if ":///" in v:
                db_path = v.split("///")[1]

                # Validate path for security
                from .utils.path_validator import validate_database_path, PathValidationError

                try:
                    # Allow ./data/ for development, /data/ for production
                    validate_database_path(db_path)
                except PathValidationError as e:
                    raise ValueError(f"Invalid database path: {e}") from e

        return v

    def get_db_path(self) -> str:
        """Extract database file path from database URL."""
        if self.database_url.startswith("sqlite"):
            # Extract path after ///
            return self.database_url.split("///")[1]
        return ""

    def get_fernet_keys(self) -> list[bytes]:
        """
        Get list of Fernet keys for decryption with rotation support.

        Returns list with current key first, then legacy keys.
        This allows trying decryption with current key first, then
        falling back to legacy keys if needed.

        Returns:
            List of encryption keys as bytes, ordered [current, legacy1, legacy2, ...]
        """
        from cryptography.fernet import Fernet

        keys: list[bytes] = []

        # Add current key
        keys.append(self.encryption_key.encode())

        # Add legacy keys if configured
        if self.legacy_encryption_keys:
            legacy_keys = [
                key.strip() for key in self.legacy_encryption_keys.split(",")
            ]
            for legacy_key in legacy_keys:
                if legacy_key:  # Skip empty strings
                    try:
                        # Validate legacy key format
                        key_bytes = legacy_key.encode()
                        Fernet(key_bytes)  # Validate format
                        keys.append(key_bytes)
                    except Exception as e:
                        # Log warning but don't fail startup
                        logger = logging.getLogger(__name__)
                        logger.warning(
                            f"Invalid legacy encryption key (skipping): {e}"
                        )

        return keys


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """
    Get the global settings instance.

    Creates the instance on first call, then returns cached instance.
    This ensures settings are loaded only once.

    Returns:
        Settings: The global settings instance
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """
    Reset the global settings instance.

    Useful for testing to force reload from environment.
    """
    global _settings
    _settings = None

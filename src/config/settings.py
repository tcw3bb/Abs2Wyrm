"""
Settings class with all application configuration.

Uses Pydantic Settings to load configuration from environment variables
with validation. All settings are type-checked at startup.
"""

import logging

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .validators import (
    validate_abs_url,
    validate_book_create_approval_mode,
    validate_bookwyrm_domain,
    validate_cors_origins,
    validate_database_url,
    validate_encryption_key,
    validate_log_level,
    validate_ntfy_priority,
    validate_ntfy_server_url,
    validate_ntfy_url,
    validate_public_base_url,
    validate_webhook_url,
)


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

    bookwyrm_use_http: bool = Field(
        default=False,
        description="Use HTTP instead of HTTPS for BookWyrm (for local testing only)",
    )

    # Security Configuration
    encryption_key: str = Field(
        ...,
        description="Fernet encryption key for sensitive data",
        min_length=32,
    )

    encryption_key_file: str | None = Field(
        default=None,
        description="Path to file containing encryption key (overrides encryption_key)",
    )

    legacy_encryption_keys: str | None = Field(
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

    progress_poll_interval_seconds: int = Field(
        default=60,
        ge=10,
        le=3600,
        description="Seconds between REST API polls for progress changes",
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

    ntfy_url: str | None = Field(
        default=None,
        description="ntfy topic URL for notifications",
    )

    # ntfy Configuration (Phase 8)
    ntfy_enabled: bool = Field(
        default=False,
        description="Enable ntfy.sh alert integration",
    )

    ntfy_server_url: str = Field(
        default="https://ntfy.sh",
        description="ntfy server URL (default: https://ntfy.sh)",
    )

    ntfy_topic: str = Field(
        default="",
        description="ntfy topic name (required if ntfy_enabled=True)",
    )

    ntfy_token: str | None = Field(
        default=None,
        description="ntfy authentication token (optional)",
    )

    ntfy_priority: str = Field(
        default="default",
        description="Default ntfy priority: default, min, low, high, urgent",
    )

    alert_auth_failures_threshold: int = Field(
        default=5,
        ge=1,
        le=100,
        description="Alert after N consecutive authentication failures",
    )

    alert_sync_failures_threshold: int = Field(
        default=3,
        ge=1,
        le=100,
        description="Alert after N consecutive sync failures",
    )

    alert_connection_timeout_minutes: int = Field(
        default=30,
        ge=1,
        le=1440,
        description="Alert if service disconnected for more than N minutes",
    )

    enable_abs_quick_match: bool = Field(
        default=True,
        description="Trigger ABS Quick Match (Audible lookup) when fuzzy matching fails with no ISBN/ASIN",
    )

    enable_book_create: bool = Field(
        default=False,
        description="Enable BookWyrm create-book approval workflow",
    )

    book_create_approval_mode: str = Field(
        default="none",
        description="Book create approval mode: none or ntfy",
    )

    book_create_approval_ttl_minutes: int = Field(
        default=15,
        ge=1,
        le=1440,
        description="Approval token TTL in minutes",
    )

    book_create_max_per_day: int = Field(
        default=3,
        ge=1,
        le=1000,
        description="Maximum approved create-book requests per user per day",
    )

    public_base_url: str | None = Field(
        default=None,
        description="Publicly reachable service base URL for approval links",
    )

    book_create_approval_secret: str | None = Field(
        default=None,
        description="HMAC signing secret for book create approval tokens",
    )

    enable_webhooks: bool = Field(
        default=False,
        description="Enable webhook notifications",
    )

    webhook_url: str | None = Field(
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

    # Dry-Run Mode
    dry_run: bool = Field(
        default=False,
        description="Enable dry-run mode - logs actions without making changes to BookWyrm",
    )

    # Logging Configuration
    log_level: str = Field(
        default="INFO",
        description="Log level",
    )

    log_file: str | None = Field(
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

    # Default User Configuration (for initial setup)
    default_user_username: str | None = Field(
        default=None,
        description="Default Audiobookshelf username (creates user on startup if not exists)",
    )

    default_user_abs_api_key: str | None = Field(
        default=None,
        description="Default user's Audiobookshelf API key",
    )

    default_user_abs_password: str | None = Field(
        default=None,
        description="Default user's Audiobookshelf password (alternative to API key)",
    )

    default_user_bookwyrm_username: str | None = Field(
        default=None,
        description="Default user's BookWyrm username",
    )

    default_user_bookwyrm_password: str | None = Field(
        default=None,
        description="Default user's BookWyrm password",
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level_field(cls, v: str) -> str:
        """Validate log level is a valid logging level."""
        return validate_log_level(v)

    @field_validator("abs_url")
    @classmethod
    def validate_abs_url_field(cls, v: str) -> str:
        """Validate ABS URL format."""
        return validate_abs_url(v)

    @field_validator("bookwyrm_domain")
    @classmethod
    def validate_bookwyrm_domain_field(cls, v: str) -> str:
        """Validate BookWyrm domain format."""
        return validate_bookwyrm_domain(v)

    @field_validator("encryption_key")
    @classmethod
    def validate_encryption_key_field(cls, v: str, info: object) -> str:
        """Validate encryption key is a valid Fernet key."""
        return validate_encryption_key(v, info)

    @field_validator("ntfy_url")
    @classmethod
    def validate_ntfy_url_field(cls, v: str | None) -> str | None:
        """Validate ntfy URL if provided."""
        return validate_ntfy_url(v)

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url_field(cls, v: str | None) -> str | None:
        """Validate webhook URL if provided."""
        return validate_webhook_url(v)

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins_field(cls, v: str) -> str:
        """Validate CORS origins - reject wildcards for security."""
        return validate_cors_origins(v)

    @field_validator("database_url")
    @classmethod
    def validate_database_url_field(cls, v: str) -> str:
        """Validate database URL and path."""
        return validate_database_url(v)

    @field_validator("ntfy_priority")
    @classmethod
    def validate_ntfy_priority_field(cls, v: str) -> str:
        """Validate ntfy priority is a valid value."""
        return validate_ntfy_priority(v)

    @field_validator("ntfy_server_url")
    @classmethod
    def validate_ntfy_server_url_field(cls, v: str) -> str:
        """Validate ntfy server URL format."""
        return validate_ntfy_server_url(v)

    @field_validator("public_base_url")
    @classmethod
    def validate_public_base_url_field(cls, v: str | None) -> str | None:
        """Validate public base URL format."""
        return validate_public_base_url(v)

    @field_validator("book_create_approval_mode")
    @classmethod
    def validate_book_create_approval_mode_field(cls, v: str) -> str:
        """Validate book create approval mode."""
        return validate_book_create_approval_mode(v)

    @model_validator(mode="after")
    def validate_ntfy_topic_when_enabled(self) -> "Settings":
        """Validate ntfy topic is non-empty when ntfy is enabled."""
        if self.ntfy_enabled and not self.ntfy_topic:
            raise ValueError(
                "NTFY_TOPIC is required when NTFY_ENABLED=True. "
                "Set a topic name for your ntfy alerts."
            )

        if self.enable_book_create and self.book_create_approval_mode == "ntfy":
            if not self.public_base_url:
                raise ValueError(
                    "PUBLIC_BASE_URL is required when book create approval mode is ntfy"
                )
            if not self.book_create_approval_secret:
                raise ValueError(
                    "BOOK_CREATE_APPROVAL_SECRET is required when book create approval is enabled"
                )

        return self

    @property
    def bookwyrm_base_url(self) -> str:
        """Get full BookWyrm base URL with https:// or http:// (if use_http is True)."""
        protocol = "http" if self.bookwyrm_use_http else "https"
        return f"{protocol}://{self.bookwyrm_domain}"

    @property
    def log_level_int(self) -> int:
        """Get log level as integer for logging module."""
        level: int = getattr(logging, self.log_level)
        return level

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
                        logger.warning(f"Invalid legacy encryption key (skipping): {e}")

        return keys

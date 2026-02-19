"""
SQLAlchemy database models.

Defines User, BookMapping, SyncState, and SyncLog models with proper
relationships and constraints for multi-user support.
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Base class for all database models."""


class User(Base):
    """
    User model for storing user credentials and settings.

    Passwords and session cookies are encrypted using Fernet.
    """

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    abs_password = Column(LargeBinary, nullable=True)  # Optional if using API key
    abs_api_key = Column(LargeBinary, nullable=True)  # Alternative to password
    bookwyrm_username = Column(String(255), nullable=False)
    bookwyrm_password = Column(LargeBinary, nullable=False)
    bookwyrm_session = Column(LargeBinary, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Session management
    # DEPRECATED: These fields are no longer actively maintained as of session simplification.
    # Session validity is now checked by testing endpoints directly rather than DB timestamps.
    # These fields remain for backward compatibility and may be removed in a future migration.
    last_activity_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True
    )
    session_expires_at = Column(DateTime, nullable=True)

    # Per-user sync configuration
    auto_add_books = Column(Boolean, default=True, nullable=False)
    pause_detection_minutes = Column(Integer, default=2, nullable=False)
    min_progress_change = Column(Integer, default=5, nullable=False)

    # Relationships
    book_mappings = relationship(
        "BookMapping", back_populates="user", cascade="all, delete-orphan"
    )
    sync_states = relationship(
        "SyncState", back_populates="user", cascade="all, delete-orphan"
    )
    sync_logs = relationship(
        "SyncLog", back_populates="user", cascade="all, delete-orphan"
    )
    failed_syncs = relationship(
        "FailedSync", back_populates="user", cascade="all, delete-orphan"
    )
    book_create_requests = relationship(
        "BookCreateRequest", back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<User(id={self.id}, username='{self.username}', "
            f"is_active={self.is_active})>"
        )


class BookMapping(Base):
    """
    Book mapping model linking ABS library items to BookWyrm books.

    Each mapping is user-specific with confidence score and manual flag.
    """

    __tablename__ = "book_mappings"
    __table_args__ = (
        UniqueConstraint("user_id", "abs_library_item_id", name="uq_user_abs_book"),
        Index("ix_book_mappings_user_id", "user_id"),
        Index("ix_book_mappings_abs_library_item_id", "abs_library_item_id"),
        Index("ix_book_mappings_bookwyrm_book_id", "bookwyrm_book_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    abs_library_item_id = Column(String(255), nullable=False)
    bookwyrm_book_id = Column(String(255), nullable=False)
    confidence_score = Column(Float, nullable=False, default=0.0)
    is_manual = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", back_populates="book_mappings")

    def __repr__(self) -> str:
        return (
            f"<BookMapping(id={self.id}, user_id={self.user_id}, "
            f"abs_item='{self.abs_library_item_id}', "
            f"bookwyrm_id='{self.bookwyrm_book_id}', "
            f"confidence={self.confidence_score:.2f}, manual={self.is_manual})>"
        )


class SyncState(Base):
    """
    Sync state model tracking last sync information per book per user.

    Used to detect changes and prevent duplicate syncs.
    """

    __tablename__ = "sync_states"
    __table_args__ = (
        UniqueConstraint("user_id", "abs_library_item_id", name="uq_user_abs_sync"),
        Index("ix_sync_states_user_id", "user_id"),
        Index("ix_sync_states_abs_library_item_id", "abs_library_item_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    abs_library_item_id = Column(String(255), nullable=False)
    last_sync_time = Column(DateTime, nullable=True)
    last_progress = Column(Float, nullable=True)
    sync_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="sync_states")

    def __repr__(self) -> str:
        return (
            f"<SyncState(id={self.id}, user_id={self.user_id}, "
            f"abs_item='{self.abs_library_item_id}', "
            f"last_progress={self.last_progress}, sync_count={self.sync_count})>"
        )


class SyncLog(Base):
    """
    Sync log model for tracking all sync operations.

    Stores success/failure status and error messages for debugging.
    """

    __tablename__ = "sync_logs"
    __table_args__ = (
        Index("ix_sync_logs_user_id", "user_id"),
        Index("ix_sync_logs_abs_library_item_id", "abs_library_item_id"),
        Index("ix_sync_logs_created_at", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    abs_library_item_id = Column(String(255), nullable=False)
    bookwyrm_book_id = Column(String(255), nullable=True)
    action = Column(String(50), nullable=False)
    progress = Column(Float, nullable=True)
    success = Column(Boolean, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", back_populates="sync_logs")

    def __repr__(self) -> str:
        status = "success" if self.success else "failed"
        return (
            f"<SyncLog(id={self.id}, user_id={self.user_id}, "
            f"action='{self.action}', status={status}, "
            f"abs_item='{self.abs_library_item_id}')>"
        )


class FailedSync(Base):
    """
    Failed sync model for dead letter queue.

    Records sync operations that failed after all retry attempts,
    allowing for manual intervention or background retry.
    """

    __tablename__ = "failed_syncs"
    __table_args__ = (
        Index("ix_failed_syncs_user_id", "user_id"),
        Index("ix_failed_syncs_abs_library_item_id", "abs_library_item_id"),
        Index("ix_failed_syncs_resolved", "resolved"),
        Index("ix_failed_syncs_created_at", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    abs_library_item_id = Column(String(255), nullable=False)
    bookwyrm_book_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    error_type = Column(String(100), nullable=True)
    retry_count = Column(Integer, default=0, nullable=False)
    last_attempt = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    resolved = Column(Boolean, default=False, nullable=False)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    user = relationship("User", back_populates="failed_syncs")

    def __repr__(self) -> str:
        status = "resolved" if self.resolved else "pending"
        return (
            f"<FailedSync(id={self.id}, user_id={self.user_id}, "
            f"abs_item='{self.abs_library_item_id}', "
            f"error_type='{self.error_type}', retry_count={self.retry_count}, "
            f"status={status})>"
        )


class AuditLog(Base):
    """
    Audit log model for recording security-relevant events.

    Records authentication attempts, permission changes, data access,
    and configuration changes for compliance and security monitoring.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_timestamp", "timestamp"),
        Index("ix_audit_logs_user_id", "user_id"),
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_request_id", "request_id"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50), nullable=False)
    resource_id = Column(Integer, nullable=True)
    ip_address = Column(String(45), nullable=True)  # IPv6 compatible
    user_agent = Column(String(500), nullable=True)
    request_id = Column(String(50), nullable=True)
    status = Column(String(20), nullable=False)  # success, failure, error
    details = Column(JSON, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<AuditLog(id={self.id}, action='{self.action}', "
            f"resource_type='{self.resource_type}', status='{self.status}', "
            f"timestamp={self.timestamp})>"
        )


class BookCreateRequest(Base):
    """
    Book create request model for approval workflow.

    Tracks requests to create books in BookWyrm with approval tokens
    and execution status.
    """

    __tablename__ = "book_create_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'executing', 'executed', 'failed')",
            name="ck_book_create_requests_status",
        ),
        UniqueConstraint("idempotency_key", name="uq_book_create_requests_idempotency"),
        Index("ix_book_create_requests_user_id_status", "user_id", "status"),
        Index("ix_book_create_requests_abs_library_item_id", "abs_library_item_id"),
        Index("ix_book_create_requests_token_expires_at", "token_expires_at"),
        Index("ix_book_create_requests_token_hash", "token_hash"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    abs_library_item_id = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default="pending")
    payload_json = Column(JSON, nullable=True)
    risk_reason = Column(Text, nullable=True)
    idempotency_key = Column(String(255), nullable=False, unique=True)
    token_hash = Column(String(255), nullable=True)
    token_expires_at = Column(DateTime, nullable=True)
    token_used_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejected_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    bookwyrm_book_id = Column(String(255), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    user = relationship("User", back_populates="book_create_requests")

    def __repr__(self) -> str:
        return (
            f"<BookCreateRequest(id={self.id}, user_id={self.user_id}, "
            f"abs_item='{self.abs_library_item_id}', status='{self.status}')>"
        )

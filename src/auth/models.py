"""
SQLAlchemy model for API key authentication.

Defines ApiKey model with bcrypt hashing, scopes, expiration, and usage tracking.
"""

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import relationship

from src.database.models import Base


class ApiKey(Base):
    """
    API Key model for authenticating API requests.

    Each API key is associated with a user and has scoped permissions.
    Keys are hashed using bcrypt before storage for security.
    """

    __tablename__ = "api_keys"
    __table_args__ = (
        Index("ix_api_keys_key_hash", "key_hash"),
        Index("ix_api_keys_key_prefix", "key_prefix"),
        Index("ix_api_keys_user_id", "user_id"),
        Index("ix_api_keys_is_active", "is_active"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    key_hash = Column(String(255), nullable=False)
    key_prefix = Column(String(64), nullable=True)  # SHA-256 prefix for fast lookup
    name = Column(String(255), nullable=False)
    scopes = Column(JSON, nullable=False, default=list)
    is_active = Column(Boolean, default=True, nullable=False)
    expires_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    user = relationship("User", backref="api_keys")

    def __repr__(self) -> str:
        return (
            f"<ApiKey(id={self.id}, user_id={self.user_id}, "
            f"name='{self.name}', is_active={self.is_active}, "
            f"scopes={self.scopes})>"
        )

    def is_expired(self) -> bool:
        """
        Check if the API key has expired.

        Returns:
            bool: True if key is expired, False otherwise.
        """
        expires_at = cast(datetime | None, self.expires_at)
        if expires_at is None:
            return False
        return datetime.now(UTC) > expires_at

    def has_scope(self, scope: str) -> bool:
        """
        Check if the API key has a specific scope.

        Args:
            scope: The scope to check for.

        Returns:
            bool: True if key has the scope, False otherwise.
        """
        if not isinstance(self.scopes, list):
            return False
        return scope in self.scopes

    async def update_last_used(self, session: AsyncSession) -> None:
        """
        Update the last_used_at timestamp.

        Args:
            session: SQLAlchemy async session.
        """
        cast(Any, self).last_used_at = datetime.now(UTC)
        await session.commit()

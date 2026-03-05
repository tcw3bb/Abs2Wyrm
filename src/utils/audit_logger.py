"""
Audit logging utilities for recording security-relevant events.

Provides functions to log authentication, authorization, and data access events
to a dedicated audit log table for compliance and security monitoring.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Forbidden keys that should never be logged in audit details
FORBIDDEN_DETAIL_KEYS = {
    "password",
    "token",
    "key",
    "secret",
    "api_key",
    "abs_password",
    "bookwyrm_password",
    "encryption_key",
    "session_cookie",
    "authorization",
    "bearer",
}


async def log_audit_event(
    db: AsyncSession,
    action: str,
    resource_type: str,
    resource_id: int | None = None,
    user_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    status: str = "success",
    details: dict[str, Any] | None = None,
) -> None:
    """
    Log an audit event to the database.

    Records security-relevant events like authentication attempts, permission
    changes, and data modifications for compliance and security monitoring.

    Args:
        db: Database session.
        action: Action performed (e.g., 'user.login', 'user.created', 'mapping.deleted').
        resource_type: Type of resource affected (e.g., 'user', 'book_mapping', 'config').
        resource_id: ID of the affected resource (optional).
        user_id: ID of user who performed the action (optional for auth events).
        ip_address: IP address of the client.
        user_agent: User agent string of the client.
        request_id: Request ID for correlation.
        status: Status of the action ('success', 'failure', 'error').
        details: Additional details as JSON (sanitized, no sensitive data).

    Example:
        >>> await log_audit_event(
        ...     db=session,
        ...     action="user.login",
        ...     resource_type="user",
        ...     user_id=42,
        ...     ip_address="192.168.1.100",
        ...     status="success"
        ... )

        >>> await log_audit_event(
        ...     db=session,
        ...     action="user.login",
        ...     resource_type="user",
        ...     ip_address="192.168.1.100",
        ...     status="failure",
        ...     details={"reason": "invalid_password", "username": "alice"}
        ... )
    """
    try:
        # Import here to avoid circular dependency
        from src.database.models import AuditLog

        # Validate details dict doesn't contain sensitive keys
        if details:
            forbidden = {k.lower() for k in details} & FORBIDDEN_DETAIL_KEYS
            if forbidden:
                raise ValueError(
                    f"Forbidden keys in audit details: {forbidden}. "
                    f"Never log sensitive data like passwords, tokens, or API keys."
                )

        # Create audit log entry
        audit_log = AuditLog(
            timestamp=datetime.now(UTC),
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            request_id=request_id,
            status=status,
            details=details,
        )

        db.add(audit_log)
        await db.commit()

        # Also log to application logger
        logger.info(
            f"Audit: {action} on {resource_type} (status={status})",
            extra={
                "audit_event": True,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "user_id": user_id,
                "status": status,
                "request_id": request_id,
            },
        )

    except SQLAlchemyError as e:
        # Log error but don't fail the request
        logger.error(f"Failed to log audit event: {e}", exc_info=True)
        await db.rollback()
    except Exception as e:
        # Catch any other exceptions to prevent audit logging from breaking requests
        logger.error(f"Unexpected error logging audit event: {e}", exc_info=True)


async def log_authentication_attempt(
    db: AsyncSession,
    username: str,
    success: bool,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    user_id: int | None = None,
    failure_reason: str | None = None,
) -> None:
    """
    Log an authentication attempt.

    Args:
        db: Database session.
        username: Username attempting to authenticate.
        success: Whether authentication succeeded.
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
        user_id: User ID if authentication succeeded.
        failure_reason: Reason for failure (if applicable).

    Example:
        >>> await log_authentication_attempt(
        ...     db=session,
        ...     username="alice",
        ...     success=True,
        ...     ip_address="192.168.1.100",
        ...     user_id=42
        ... )
    """
    details = {"username": username}
    if failure_reason:
        details["failure_reason"] = failure_reason

    await log_audit_event(
        db=db,
        action="user.login_attempt" if success else "user.login_failed",
        resource_type="user",
        resource_id=user_id,
        user_id=user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success" if success else "failure",
        details=details,
    )


async def log_user_creation(
    db: AsyncSession,
    user_id: int,
    username: str,
    created_by_user_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> None:
    """
    Log user creation event.

    Args:
        db: Database session.
        user_id: ID of created user.
        username: Username of created user.
        created_by_user_id: ID of user who created this user (if applicable).
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
    """
    await log_audit_event(
        db=db,
        action="user.created",
        resource_type="user",
        resource_id=user_id,
        user_id=created_by_user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success",
        details={"username": username},
    )


async def log_user_deletion(
    db: AsyncSession,
    user_id: int,
    username: str,
    deleted_by_user_id: int,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> None:
    """
    Log user deletion event.

    Args:
        db: Database session.
        user_id: ID of deleted user.
        username: Username of deleted user.
        deleted_by_user_id: ID of user who deleted this user.
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
    """
    await log_audit_event(
        db=db,
        action="user.deleted",
        resource_type="user",
        resource_id=user_id,
        user_id=deleted_by_user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success",
        details={"username": username},
    )


async def log_permission_change(
    db: AsyncSession,
    user_id: int,
    changed_by_user_id: int,
    permission_change: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> None:
    """
    Log permission/role change event.

    Args:
        db: Database session.
        user_id: ID of user whose permissions changed.
        changed_by_user_id: ID of user who made the change.
        permission_change: Description of permission change.
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
    """
    await log_audit_event(
        db=db,
        action="user.permission_changed",
        resource_type="user",
        resource_id=user_id,
        user_id=changed_by_user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success",
        details={"change": permission_change},
    )


async def log_data_access(
    db: AsyncSession,
    resource_type: str,
    resource_id: int,
    user_id: int,
    action: str = "read",
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> None:
    """
    Log data access event.

    Args:
        db: Database session.
        resource_type: Type of resource accessed.
        resource_id: ID of resource accessed.
        user_id: ID of user who accessed the resource.
        action: Action performed (read, update, delete).
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
    """
    await log_audit_event(
        db=db,
        action=f"{resource_type}.{action}",
        resource_type=resource_type,
        resource_id=resource_id,
        user_id=user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success",
    )


async def log_configuration_change(
    db: AsyncSession,
    config_key: str,
    old_value: Any,
    new_value: Any,
    user_id: int,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> None:
    """
    Log configuration change event.

    Args:
        db: Database session.
        config_key: Configuration key that changed.
        old_value: Previous value (sanitized).
        new_value: New value (sanitized).
        user_id: ID of user who made the change.
        ip_address: Client IP address.
        user_agent: Client user agent.
        request_id: Request ID for correlation.
    """
    await log_audit_event(
        db=db,
        action="config.changed",
        resource_type="config",
        user_id=user_id,
        ip_address=ip_address,
        user_agent=user_agent,
        request_id=request_id,
        status="success",
        details={
            "config_key": config_key,
            "old_value": str(old_value),
            "new_value": str(new_value),
        },
    )

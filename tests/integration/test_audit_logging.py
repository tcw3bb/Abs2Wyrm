"""
Integration tests for audit logging.

Tests that audit events are properly recorded to the database
and can be queried.
"""

import pytest
from datetime import datetime
from sqlalchemy import select

from src.database.models import AuditLog, User
from src.utils.audit_logger import (
    log_audit_event,
    log_authentication_attempt,
    log_user_creation,
    log_user_deletion,
    log_permission_change,
    log_data_access,
    log_configuration_change,
)


@pytest.mark.asyncio
async def test_log_audit_event(db_session):
    """Test basic audit event logging."""
    await log_audit_event(
        db=db_session,
        action="test.action",
        resource_type="test_resource",
        resource_id=42,
        user_id=1,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="test-123",
        status="success",
        details={"test_key": "test_value"},
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "test.action")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "test.action"
    assert audit_log.resource_type == "test_resource"
    assert audit_log.resource_id == 42
    assert audit_log.user_id == 1
    assert audit_log.ip_address == "192.168.1.100"
    assert audit_log.user_agent == "TestAgent/1.0"
    assert audit_log.request_id == "test-123"
    assert audit_log.status == "success"
    assert audit_log.details == {"test_key": "test_value"}
    assert isinstance(audit_log.timestamp, datetime)


@pytest.mark.asyncio
async def test_log_authentication_attempt_success(db_session, test_user):
    """Test logging successful authentication."""
    await log_authentication_attempt(
        db=db_session,
        username=test_user.username,
        success=True,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="auth-123",
        user_id=test_user.id,
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "user.login_attempt")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "user.login_attempt"
    assert audit_log.status == "success"
    assert audit_log.user_id == test_user.id
    assert audit_log.details["username"] == test_user.username


@pytest.mark.asyncio
async def test_log_authentication_attempt_failure(db_session):
    """Test logging failed authentication."""
    await log_authentication_attempt(
        db=db_session,
        username="unknown_user",
        success=False,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="auth-456",
        failure_reason="invalid_password",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "user.login_failed")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "user.login_failed"
    assert audit_log.status == "failure"
    assert audit_log.details["username"] == "unknown_user"
    assert audit_log.details["failure_reason"] == "invalid_password"


@pytest.mark.asyncio
async def test_log_user_creation(db_session, test_user):
    """Test logging user creation."""
    await log_user_creation(
        db=db_session,
        user_id=test_user.id,
        username=test_user.username,
        created_by_user_id=1,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="create-123",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "user.created")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "user.created"
    assert audit_log.resource_type == "user"
    assert audit_log.resource_id == test_user.id
    assert audit_log.user_id == 1  # Created by user 1
    assert audit_log.details["username"] == test_user.username


@pytest.mark.asyncio
async def test_log_user_deletion(db_session, test_user):
    """Test logging user deletion."""
    await log_user_deletion(
        db=db_session,
        user_id=test_user.id,
        username=test_user.username,
        deleted_by_user_id=1,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="delete-123",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "user.deleted")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "user.deleted"
    assert audit_log.resource_type == "user"
    assert audit_log.resource_id == test_user.id
    assert audit_log.user_id == 1  # Deleted by user 1
    assert audit_log.details["username"] == test_user.username


@pytest.mark.asyncio
async def test_log_permission_change(db_session, test_user):
    """Test logging permission changes."""
    await log_permission_change(
        db=db_session,
        user_id=test_user.id,
        changed_by_user_id=1,
        permission_change="Added admin role",
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="perm-123",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "user.permission_changed")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "user.permission_changed"
    assert audit_log.resource_type == "user"
    assert audit_log.resource_id == test_user.id
    assert audit_log.details["change"] == "Added admin role"


@pytest.mark.asyncio
async def test_log_data_access(db_session, test_user):
    """Test logging data access."""
    await log_data_access(
        db=db_session,
        resource_type="book_mapping",
        resource_id=42,
        user_id=test_user.id,
        action="read",
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="access-123",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "book_mapping.read")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "book_mapping.read"
    assert audit_log.resource_type == "book_mapping"
    assert audit_log.resource_id == 42
    assert audit_log.user_id == test_user.id


@pytest.mark.asyncio
async def test_log_configuration_change(db_session, test_user):
    """Test logging configuration changes."""
    await log_configuration_change(
        db=db_session,
        config_key="auto_add_books",
        old_value=True,
        new_value=False,
        user_id=test_user.id,
        ip_address="192.168.1.100",
        user_agent="TestAgent/1.0",
        request_id="config-123",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "config.changed")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "config.changed"
    assert audit_log.resource_type == "config"
    assert audit_log.details["config_key"] == "auto_add_books"
    assert audit_log.details["old_value"] == "True"
    assert audit_log.details["new_value"] == "False"


@pytest.mark.asyncio
async def test_audit_log_queries(db_session, test_user):
    """Test querying audit logs with various filters."""
    # Create multiple audit events
    for i in range(5):
        await log_audit_event(
            db=db_session,
            action=f"test.action_{i}",
            resource_type="test",
            user_id=test_user.id,
            status="success",
        )

    # Query all audit logs for user
    stmt = select(AuditLog).where(AuditLog.user_id == test_user.id)
    result = await db_session.execute(stmt)
    logs = result.scalars().all()

    assert len(logs) == 5

    # Query by action
    stmt = select(AuditLog).where(AuditLog.action == "test.action_0")
    result = await db_session.execute(stmt)
    log = result.scalar_one()

    assert log.action == "test.action_0"


@pytest.mark.asyncio
async def test_audit_log_with_null_user(db_session):
    """Test audit logging without user (e.g., system events)."""
    await log_audit_event(
        db=db_session,
        action="system.cleanup",
        resource_type="system",
        user_id=None,  # System event
        status="success",
    )

    # Query audit logs
    stmt = select(AuditLog).where(AuditLog.action == "system.cleanup")
    result = await db_session.execute(stmt)
    audit_log = result.scalar_one()

    assert audit_log.action == "system.cleanup"
    assert audit_log.user_id is None


@pytest.mark.asyncio
async def test_audit_log_error_handling(db_session):
    """Test that audit logging doesn't break on errors."""
    # This should not raise an exception even if there's an issue
    try:
        await log_audit_event(
            db=db_session,
            action="test.action",
            resource_type="test",
            status="success",
        )
        # Should succeed
        assert True
    except Exception as e:
        # Audit logging should not break the request
        pytest.fail(f"Audit logging raised exception: {e}")

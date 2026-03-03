"""
Dashboard API request/response schemas.

Provides Pydantic models for dashboard endpoints including
stats, recent syncs, errors, and user activity.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DashboardStats(BaseModel):
    """Overall system statistics response."""

    total_users: int = Field(ge=0, description="Total number of users")
    active_users: int = Field(ge=0, description="Number of active users")
    total_book_mappings: int = Field(ge=0, description="Total book mappings")
    auto_mapped: int = Field(ge=0, description="Auto-matched mappings")
    manual_mapped: int = Field(ge=0, description="Manually mapped books")
    total_syncs: int = Field(ge=0, description="Total sync operations")
    successful_syncs: int = Field(ge=0, description="Successful sync operations")
    failed_syncs: int = Field(ge=0, description="Failed sync operations")
    pending_failures: int = Field(ge=0, description="Unresolved failed sync records")
    sync_success_rate: float = Field(
        ge=0, le=100, description="Sync success rate percentage"
    )
    last_sync_time: datetime | None = Field(
        None, description="Timestamp of last sync operation"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_users": 3,
                "active_users": 2,
                "total_book_mappings": 45,
                "auto_mapped": 38,
                "manual_mapped": 7,
                "total_syncs": 1234,
                "successful_syncs": 1200,
                "failed_syncs": 34,
                "pending_failures": 5,
                "sync_success_rate": 97.2,
                "last_sync_time": "2026-02-18T14:30:00Z",
            }
        }
    )


class RecentSyncItem(BaseModel):
    """Individual sync log entry."""

    id: int = Field(gt=0, description="Sync log ID")
    user_id: int = Field(gt=0, description="User ID")
    username: str = Field(max_length=255, description="Username")
    abs_library_item_id: str = Field(max_length=255, description="ABS library item ID")
    bookwyrm_book_id: str | None = Field(None, description="BookWyrm book ID")
    action: str = Field(max_length=50, description="Sync action type")
    progress: float | None = Field(
        None, ge=0, le=100, description="Progress percentage"
    )
    success: bool = Field(description="Whether sync succeeded")
    error_message: str | None = Field(None, description="Error message if failed")
    created_at: datetime = Field(description="Sync timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1234,
                "user_id": 1,
                "username": "john",
                "abs_library_item_id": "abc123",
                "bookwyrm_book_id": "5678",
                "action": "progress_update",
                "progress": 75.0,
                "success": True,
                "error_message": None,
                "created_at": "2026-02-18T14:30:00Z",
            }
        },
    )


class RecentSyncsResponse(BaseModel):
    """Paginated recent sync operations response."""

    syncs: list[RecentSyncItem] = Field(description="List of sync entries")
    total: int = Field(ge=0, description="Total matching syncs")
    limit: int = Field(gt=0, le=100, description="Items per page")
    offset: int = Field(ge=0, description="Offset for pagination")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "syncs": [
                    {
                        "id": 1234,
                        "user_id": 1,
                        "username": "john",
                        "abs_library_item_id": "abc123",
                        "bookwyrm_book_id": "5678",
                        "action": "progress_update",
                        "progress": 75.0,
                        "success": True,
                        "error_message": None,
                        "created_at": "2026-02-18T14:30:00Z",
                    }
                ],
                "total": 100,
                "limit": 20,
                "offset": 0,
            }
        }
    )


class ErrorEntry(BaseModel):
    """Individual failed sync entry."""

    id: int = Field(gt=0, description="Failed sync ID")
    user_id: int = Field(gt=0, description="User ID")
    username: str = Field(max_length=255, description="Username")
    abs_library_item_id: str = Field(max_length=255, description="ABS library item ID")
    bookwyrm_book_id: str | None = Field(None, description="BookWyrm book ID")
    error_type: str | None = Field(None, max_length=100, description="Error type")
    error_message: str | None = Field(None, description="Error message")
    retry_count: int = Field(ge=0, description="Number of retry attempts")
    last_attempt: datetime = Field(description="Last retry timestamp")
    created_at: datetime = Field(description="Initial failure timestamp")
    resolved: bool = Field(description="Whether this failure is resolved")
    resolved_at: datetime | None = Field(None, description="Resolution timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 45,
                "user_id": 1,
                "username": "john",
                "abs_library_item_id": "abc123",
                "bookwyrm_book_id": None,
                "error_type": "ConnectionError",
                "error_message": "Connection timeout after 30s",
                "retry_count": 3,
                "last_attempt": "2026-02-18T14:00:00Z",
                "created_at": "2026-02-18T12:00:00Z",
                "resolved": False,
                "resolved_at": None,
            }
        },
    )


class ErrorTypeCount(BaseModel):
    """Count of errors by type."""

    error_type: str | None = Field(None, max_length=100, description="Error type")
    count: int = Field(ge=0, description="Number of occurrences")

    model_config = ConfigDict(
        json_schema_extra={"example": {"error_type": "ConnectionError", "count": 2}}
    )


class ErrorsResponse(BaseModel):
    """Recent errors response with aggregation."""

    unresolved_count: int = Field(ge=0, description="Total unresolved failures")
    errors: list[ErrorEntry] = Field(description="List of error entries")
    error_types: list[ErrorTypeCount] = Field(
        description="Error counts grouped by type"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "unresolved_count": 5,
                "errors": [
                    {
                        "id": 45,
                        "user_id": 1,
                        "username": "john",
                        "abs_library_item_id": "abc123",
                        "bookwyrm_book_id": None,
                        "error_type": "ConnectionError",
                        "error_message": "Connection timeout",
                        "retry_count": 3,
                        "last_attempt": "2026-02-18T14:00:00Z",
                        "created_at": "2026-02-18T12:00:00Z",
                        "resolved": False,
                        "resolved_at": None,
                    }
                ],
                "error_types": [
                    {"error_type": "ConnectionError", "count": 2},
                    {"error_type": "AuthenticationError", "count": 1},
                ],
            }
        }
    )


class UserActivity(BaseModel):
    """User activity summary."""

    user_id: int = Field(gt=0, description="User ID")
    username: str = Field(max_length=255, description="Username")
    is_active: bool = Field(description="Whether user is active")
    total_mappings: int = Field(ge=0, description="Total book mappings")
    total_syncs: int = Field(ge=0, description="Total sync operations")
    successful_syncs: int = Field(ge=0, description="Successful sync operations")
    failed_syncs: int = Field(ge=0, description="Failed sync operations")
    last_sync_time: datetime | None = Field(None, description="Timestamp of last sync")
    created_at: datetime = Field(description="User creation timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "user_id": 1,
                "username": "john",
                "is_active": True,
                "total_mappings": 25,
                "total_syncs": 500,
                "successful_syncs": 495,
                "failed_syncs": 5,
                "last_sync_time": "2026-02-18T14:30:00Z",
                "created_at": "2026-01-15T10:00:00Z",
            }
        },
    )


class UsersResponse(BaseModel):
    """User activity list response."""

    users: list[UserActivity] = Field(description="List of user activities")
    total: int = Field(ge=0, description="Total number of users")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "users": [
                    {
                        "user_id": 1,
                        "username": "john",
                        "is_active": True,
                        "total_mappings": 25,
                        "total_syncs": 500,
                        "successful_syncs": 495,
                        "failed_syncs": 5,
                        "last_sync_time": "2026-02-18T14:30:00Z",
                        "created_at": "2026-01-15T10:00:00Z",
                    }
                ],
                "total": 3,
            }
        }
    )

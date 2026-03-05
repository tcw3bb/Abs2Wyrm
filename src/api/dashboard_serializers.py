"""Response serializers for dashboard API endpoints."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from src.schemas.dashboard import (
    DashboardStats,
    ErrorEntry,
    ErrorsResponse,
    ErrorTypeCount,
    RecentSyncItem,
    RecentSyncsResponse,
    UserActivity,
    UsersResponse,
)


def serialize_dashboard_stats(
    *,
    total_users: int,
    active_users: int,
    total_mappings: int,
    manual_mapped: int,
    total_syncs: int,
    successful_syncs: int,
    pending_failures: int,
    last_sync_time: datetime | None,
) -> DashboardStats:
    auto_mapped = total_mappings - manual_mapped
    failed_syncs = total_syncs - successful_syncs
    success_rate = (successful_syncs / total_syncs * 100) if total_syncs > 0 else 0.0

    return DashboardStats(
        total_users=total_users,
        active_users=active_users,
        total_book_mappings=total_mappings,
        auto_mapped=auto_mapped,
        manual_mapped=manual_mapped,
        total_syncs=total_syncs,
        successful_syncs=successful_syncs,
        failed_syncs=failed_syncs,
        pending_failures=pending_failures,
        sync_success_rate=round(success_rate, 2),
        last_sync_time=last_sync_time,
    )


def serialize_recent_syncs(
    rows: Sequence[tuple[Any, str]],
    *,
    total: int,
    limit: int,
    offset: int,
) -> RecentSyncsResponse:
    syncs = [
        RecentSyncItem(
            id=sync_log.id,
            user_id=sync_log.user_id,
            username=username,
            abs_library_item_id=sync_log.abs_library_item_id,
            bookwyrm_book_id=sync_log.bookwyrm_book_id,
            action=sync_log.action,
            progress=sync_log.progress,
            success=sync_log.success,
            error_message=sync_log.error_message,
            created_at=sync_log.created_at,
        )
        for sync_log, username in rows
    ]
    return RecentSyncsResponse(syncs=syncs, total=total, limit=limit, offset=offset)


def serialize_error_types(rows: Sequence[Any]) -> list[ErrorTypeCount]:
    return [
        ErrorTypeCount(
            error_type=row._mapping["error_type"],
            count=row._mapping["count"],
        )
        for row in rows
    ]


def serialize_errors(
    rows: Sequence[tuple[Any, str]],
    *,
    unresolved_count: int,
    error_types: list[ErrorTypeCount],
) -> ErrorsResponse:
    errors = [
        ErrorEntry(
            id=failed_sync.id,
            user_id=failed_sync.user_id,
            username=username,
            abs_library_item_id=failed_sync.abs_library_item_id,
            bookwyrm_book_id=failed_sync.bookwyrm_book_id,
            error_type=failed_sync.error_type,
            error_message=failed_sync.error_message,
            retry_count=failed_sync.retry_count,
            last_attempt=failed_sync.last_attempt,
            created_at=failed_sync.created_at,
            resolved=failed_sync.resolved,
            resolved_at=failed_sync.resolved_at,
        )
        for failed_sync, username in rows
    ]
    return ErrorsResponse(
        unresolved_count=unresolved_count,
        errors=errors,
        error_types=error_types,
    )


def serialize_users(
    rows: Sequence[tuple[Any, int | None, int | None, int | None, Any]],
    *,
    total_users: int,
) -> UsersResponse:
    users = [
        UserActivity(
            user_id=user.id,
            username=user.username,
            is_active=user.is_active,
            total_mappings=mapping_count or 0,
            total_syncs=sync_count or 0,
            successful_syncs=success_count or 0,
            failed_syncs=(sync_count or 0) - (success_count or 0),
            last_sync_time=last_sync,
            created_at=user.created_at,
        )
        for user, mapping_count, sync_count, success_count, last_sync in rows
    ]
    return UsersResponse(users=users, total=total_users)

"""Dashboard API endpoints for operational monitoring."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.dependencies import require_scope
from src.database.models import BookMapping, FailedSync, SyncLog, User
from src.database.session import get_db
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

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_scope("admin")),
) -> DashboardStats:
    """
    Get overall system statistics.

    Returns aggregated counts for users, mappings, syncs, and failures.

    Requires admin scope.

    Returns:
        DashboardStats: Overall system statistics

    Example:
        GET /api/dashboard/stats
    """
    total_users = await db.scalar(select(func.count(User.id))) or 0
    active_users = (
        await db.scalar(select(func.count(User.id)).where(User.is_active.is_(True)))
        or 0
    )

    total_mappings = await db.scalar(select(func.count(BookMapping.id))) or 0
    manual_mapped = (
        await db.scalar(
            select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(True))
        )
        or 0
    )
    auto_mapped = total_mappings - manual_mapped

    total_syncs = await db.scalar(select(func.count(SyncLog.id))) or 0
    successful_syncs = (
        await db.scalar(select(func.count(SyncLog.id)).where(SyncLog.success.is_(True)))
        or 0
    )
    failed_syncs = total_syncs - successful_syncs

    pending_failures = (
        await db.scalar(
            select(func.count(FailedSync.id)).where(FailedSync.resolved.is_(False))
        )
        or 0
    )

    last_sync_time = await db.scalar(select(func.max(SyncLog.created_at)))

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


@router.get("/recent-syncs", response_model=RecentSyncsResponse)
async def get_recent_syncs(
    limit: Annotated[int, Query(gt=0, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    success: bool | None = None,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_scope("admin")),
) -> RecentSyncsResponse:
    """
    Get recent sync operations with pagination.

    Returns paginated list of sync logs ordered by most recent first.

    Requires admin scope.

    Args:
        limit: Maximum items to return (1-100, default: 20)
        offset: Number of items to skip (default: 0)
        user_id: Filter by specific user ID
        success: Filter by success status

    Returns:
        RecentSyncsResponse: Paginated sync entries

    Example:
        GET /api/dashboard/recent-syncs?limit=10&offset=0
    """
    conditions = []
    if user_id is not None:
        conditions.append(SyncLog.user_id == user_id)
    if success is not None:
        conditions.append(SyncLog.success == success)

    where_clause = SyncLog.id > 0
    for cond in conditions:
        where_clause = where_clause & cond

    total = await db.scalar(select(func.count(SyncLog.id)).where(where_clause)) or 0

    stmt = (
        select(SyncLog, User.username)
        .join(User, SyncLog.user_id == User.id)
        .where(where_clause)
        .order_by(SyncLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    rows = result.all()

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

    return RecentSyncsResponse(
        syncs=syncs,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/errors", response_model=ErrorsResponse)
async def get_errors(
    limit: Annotated[int, Query(gt=0, le=100)] = 20,
    resolved: bool | None = None,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_scope("admin")),
) -> ErrorsResponse:
    """
    Get recent failed syncs with error details.

    Returns failed sync records with error information and aggregation.

    Requires admin scope.

    Args:
        limit: Maximum items to return (1-100, default: 20)
        resolved: Filter by resolution status

    Returns:
        ErrorsResponse: Failed sync entries with aggregation

    Example:
        GET /api/dashboard/errors?limit=10
    """
    unresolved_count = (
        await db.scalar(
            select(func.count(FailedSync.id)).where(FailedSync.resolved.is_(False))
        )
        or 0
    )

    if resolved is not None:
        where_clause = FailedSync.resolved == resolved
    else:
        where_clause = FailedSync.id > 0

    error_type_stmt = (
        select(FailedSync.error_type, func.count(FailedSync.id).label("count"))
        .where(FailedSync.resolved.is_(False))
        .group_by(FailedSync.error_type)
    )
    error_type_result = await db.execute(error_type_stmt)
    error_types = [
        ErrorTypeCount(error_type=row.error_type, count=row.count)
        for row in error_type_result.all()
    ]

    stmt = (
        select(FailedSync, User.username)
        .join(User, FailedSync.user_id == User.id)
        .where(where_clause)
        .order_by(FailedSync.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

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


@router.get("/users", response_model=UsersResponse)
async def get_user_activities(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(require_scope("admin")),
) -> UsersResponse:
    """
    Get user activity summary.

    Returns aggregated activity data for all users including
    mapping counts, sync counts, and last activity timestamps.

    Requires admin scope.

    Returns:
        UsersResponse: List of user activities

    Example:
        GET /api/dashboard/users
    """
    mapping_counts = (
        select(
            BookMapping.user_id,
            func.count(BookMapping.id).label("mapping_count"),
        )
        .group_by(BookMapping.user_id)
        .subquery()
    )

    sync_counts = (
        select(
            SyncLog.user_id,
            func.count(SyncLog.id).label("sync_count"),
            func.sum(case((SyncLog.success.is_(True), 1), else_=0)).label(
                "success_count"
            ),
            func.max(SyncLog.created_at).label("last_sync"),
        )
        .group_by(SyncLog.user_id)
        .subquery()
    )

    total_users = await db.scalar(select(func.count(User.id))) or 0

    stmt = (
        select(
            User,
            mapping_counts.c.mapping_count,
            sync_counts.c.sync_count,
            sync_counts.c.success_count,
            sync_counts.c.last_sync,
        )
        .outerjoin(mapping_counts, User.id == mapping_counts.c.user_id)
        .outerjoin(sync_counts, User.id == sync_counts.c.user_id)
        .order_by(User.id)
    )
    result = await db.execute(stmt)
    rows = result.all()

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

    return UsersResponse(
        users=users,
        total=total_users,
    )

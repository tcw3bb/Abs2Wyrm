"""Dashboard API endpoints for operational monitoring."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.dashboard_queries import (
    active_users_query,
    build_errors_where_clause,
    build_recent_syncs_where_clause,
    error_types_query,
    errors_query,
    last_sync_time_query,
    manual_mappings_query,
    pending_failures_query,
    recent_syncs_query,
    recent_syncs_total_query,
    successful_syncs_query,
    total_mappings_query,
    total_syncs_query,
    total_users_query,
    unresolved_errors_count_query,
    user_activities_query,
    user_mapping_counts_subquery,
    user_sync_counts_subquery,
)
from src.api.dashboard_serializers import (
    serialize_dashboard_stats,
    serialize_error_types,
    serialize_errors,
    serialize_recent_syncs,
    serialize_users,
)
from src.auth.dependencies import require_scope
from src.database.session import get_db
from src.schemas.dashboard import (
    DashboardStats,
    ErrorsResponse,
    RecentSyncsResponse,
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
    total_users = await db.scalar(total_users_query()) or 0
    active_users = await db.scalar(active_users_query()) or 0
    total_mappings = await db.scalar(total_mappings_query()) or 0
    manual_mapped = await db.scalar(manual_mappings_query()) or 0
    total_syncs = await db.scalar(total_syncs_query()) or 0
    successful_syncs = await db.scalar(successful_syncs_query()) or 0
    pending_failures = await db.scalar(pending_failures_query()) or 0
    last_sync_time = await db.scalar(last_sync_time_query())

    return serialize_dashboard_stats(
        total_users=total_users,
        active_users=active_users,
        total_mappings=total_mappings,
        manual_mapped=manual_mapped,
        total_syncs=total_syncs,
        successful_syncs=successful_syncs,
        pending_failures=pending_failures,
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
    where_clause = build_recent_syncs_where_clause(user_id=user_id, success=success)
    total = await db.scalar(recent_syncs_total_query(where_clause)) or 0

    result = await db.execute(
        recent_syncs_query(where_clause, limit=limit, offset=offset)
    )
    rows = result.all()
    return serialize_recent_syncs(rows, total=total, limit=limit, offset=offset)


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
    unresolved_count = await db.scalar(unresolved_errors_count_query()) or 0
    where_clause = build_errors_where_clause(resolved=resolved)

    error_type_result = await db.execute(error_types_query())
    error_types = serialize_error_types(error_type_result.all())

    result = await db.execute(errors_query(where_clause, limit=limit))
    rows = result.all()

    return serialize_errors(
        rows,
        unresolved_count=unresolved_count,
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
    mapping_counts = user_mapping_counts_subquery()
    sync_counts = user_sync_counts_subquery()

    total_users = await db.scalar(total_users_query()) or 0
    result = await db.execute(user_activities_query(mapping_counts, sync_counts))
    rows = result.all()
    return serialize_users(rows, total_users=total_users)

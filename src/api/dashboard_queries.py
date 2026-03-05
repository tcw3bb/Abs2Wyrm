"""Query builders for dashboard API endpoints."""

from typing import Any

from sqlalchemy import case, func, select

from src.database.models import BookMapping, FailedSync, SyncLog, User


def total_users_query() -> Any:
    return select(func.count(User.id))


def active_users_query() -> Any:
    return select(func.count(User.id)).where(User.is_active.is_(True))


def total_mappings_query() -> Any:
    return select(func.count(BookMapping.id))


def manual_mappings_query() -> Any:
    return select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(True))


def total_syncs_query() -> Any:
    return select(func.count(SyncLog.id))


def successful_syncs_query() -> Any:
    return select(func.count(SyncLog.id)).where(SyncLog.success.is_(True))


def pending_failures_query() -> Any:
    return select(func.count(FailedSync.id)).where(FailedSync.resolved.is_(False))


def last_sync_time_query() -> Any:
    return select(func.max(SyncLog.created_at))


def build_recent_syncs_where_clause(
    user_id: int | None,
    success: bool | None,
) -> Any:
    where_clause = SyncLog.id > 0
    if user_id is not None:
        where_clause = where_clause & (SyncLog.user_id == user_id)
    if success is not None:
        where_clause = where_clause & (SyncLog.success == success)
    return where_clause


def recent_syncs_total_query(where_clause: Any) -> Any:
    return select(func.count(SyncLog.id)).where(where_clause)


def recent_syncs_query(where_clause: Any, limit: int, offset: int) -> Any:
    return (
        select(SyncLog, User.username)
        .join(User, SyncLog.user_id == User.id)
        .where(where_clause)
        .order_by(SyncLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    )


def unresolved_errors_count_query() -> Any:
    return select(func.count(FailedSync.id)).where(FailedSync.resolved.is_(False))


def build_errors_where_clause(resolved: bool | None) -> Any:
    if resolved is None:
        return FailedSync.id > 0
    return FailedSync.resolved == resolved


def error_types_query() -> Any:
    return (
        select(FailedSync.error_type, func.count(FailedSync.id).label("count"))
        .where(FailedSync.resolved.is_(False))
        .group_by(FailedSync.error_type)
    )


def errors_query(where_clause: Any, limit: int) -> Any:
    return (
        select(FailedSync, User.username)
        .join(User, FailedSync.user_id == User.id)
        .where(where_clause)
        .order_by(FailedSync.created_at.desc())
        .limit(limit)
    )


def user_mapping_counts_subquery() -> Any:
    return (
        select(
            BookMapping.user_id,
            func.count(BookMapping.id).label("mapping_count"),
        )
        .group_by(BookMapping.user_id)
        .subquery()
    )


def user_sync_counts_subquery() -> Any:
    return (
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


def user_activities_query(mapping_counts: Any, sync_counts: Any) -> Any:
    return (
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

"""Helper utilities for CLI export data operations."""

import csv
import inspect
import io
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import BookMapping, SyncLog


def serialize_datetime(dt: Any) -> str | None:
    """Serialize datetime values to ISO format."""
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.isoformat()
    return str(dt)


def to_serializable(value: Any) -> Any:
    """Convert values to JSON-serializable primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def sanitize_mapping_for_export(mapping: BookMapping) -> dict[str, Any]:
    """Return export-safe mapping fields only."""
    return {
        "id": to_serializable(mapping.id),
        "user_id": to_serializable(mapping.user_id),
        "abs_library_item_id": to_serializable(mapping.abs_library_item_id),
        "bookwyrm_book_id": to_serializable(mapping.bookwyrm_book_id),
        "confidence_score": to_serializable(mapping.confidence_score),
        "is_manual": to_serializable(mapping.is_manual),
        "created_at": serialize_datetime(mapping.created_at),
    }


def sanitize_sync_log_for_export(log: SyncLog) -> dict[str, Any]:
    """Return export-safe sync log fields only."""
    return {
        "id": to_serializable(log.id),
        "user_id": to_serializable(log.user_id),
        "abs_library_item_id": to_serializable(log.abs_library_item_id),
        "bookwyrm_book_id": to_serializable(log.bookwyrm_book_id),
        "action": to_serializable(log.action),
        "progress": to_serializable(log.progress),
        "success": to_serializable(log.success),
        "error_message": to_serializable(log.error_message),
        "created_at": serialize_datetime(log.created_at),
    }


def mappings_to_csv(mappings: list[dict[str, Any]]) -> str:
    """Convert mapping export rows to CSV."""
    if not mappings:
        return ""

    output = io.StringIO()
    fieldnames = [
        "id",
        "user_id",
        "abs_library_item_id",
        "bookwyrm_book_id",
        "confidence_score",
        "is_manual",
        "created_at",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(mappings)
    return output.getvalue()


def sync_logs_to_csv(logs: list[dict[str, Any]]) -> str:
    """Convert sync-log export rows to CSV."""
    if not logs:
        return ""

    output = io.StringIO()
    fieldnames = [
        "id",
        "user_id",
        "abs_library_item_id",
        "bookwyrm_book_id",
        "action",
        "progress",
        "success",
        "error_message",
        "created_at",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(logs)
    return output.getvalue()


async def maybe_await(value: Any) -> Any:
    """Await values when needed in tests and runtime."""
    if inspect.isawaitable(value):
        return await value
    return value


async def fetch_all_mappings(
    session: AsyncSession, batch_size: int = 10000
) -> list[dict[str, Any]]:
    """
    Fetch and sanitize all mappings ordered by newest first.

    Args:
        session: Database session
        batch_size: Maximum number of records to fetch (default: 10000)

    Returns:
        List of sanitized mapping dictionaries
    """
    stmt = select(BookMapping).order_by(BookMapping.created_at.desc()).limit(batch_size)
    result = await maybe_await(session.execute(stmt))
    mappings = result.scalars().all()
    return [sanitize_mapping_for_export(mapping) for mapping in mappings]


async def fetch_all_sync_logs(
    session: AsyncSession, batch_size: int = 10000
) -> list[dict[str, Any]]:
    """
    Fetch and sanitize all sync logs ordered by newest first.

    Args:
        session: Database session
        batch_size: Maximum number of records to fetch (default: 10000)

    Returns:
        List of sanitized sync log dictionaries
    """
    stmt = select(SyncLog).order_by(SyncLog.created_at.desc()).limit(batch_size)
    result = await maybe_await(session.execute(stmt))
    logs = result.scalars().all()
    return [sanitize_sync_log_for_export(log) for log in logs]


async def fetch_aggregate_stats(session: AsyncSession) -> dict[str, Any]:
    """Fetch aggregate user, mapping, and sync statistics."""
    from src.database.models import User

    user_count = await maybe_await(session.scalar(select(func.count(User.id))))
    mapping_count = await maybe_await(
        session.scalar(select(func.count(BookMapping.id)))
    )
    manual_mapping_count = await maybe_await(
        session.scalar(
            select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(True))
        )
    )
    auto_mapping_count = await maybe_await(
        session.scalar(
            select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(False))
        )
    )

    sync_log_count = await maybe_await(session.scalar(select(func.count(SyncLog.id))))
    successful_syncs = await maybe_await(
        session.scalar(select(func.count(SyncLog.id)).where(SyncLog.success.is_(True)))
    )
    failed_syncs = await maybe_await(
        session.scalar(select(func.count(SyncLog.id)).where(SyncLog.success.is_(False)))
    )

    return {
        "generated_at": serialize_datetime(datetime.now(UTC)),
        "users": {"total": user_count or 0},
        "mappings": {
            "total": mapping_count or 0,
            "manual": manual_mapping_count or 0,
            "automatic": auto_mapping_count or 0,
        },
        "sync_history": {
            "total_operations": sync_log_count or 0,
            "successful": successful_syncs or 0,
            "failed": failed_syncs or 0,
            "success_rate": (
                round((successful_syncs or 0) / (sync_log_count or 1) * 100, 2)
                if sync_log_count
                else 0.0
            ),
        },
    }

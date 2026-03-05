"""
Export command for Abs2Wyrm CLI.

Provides export functionality for mappings, sync history, and aggregate stats.
"""

import asyncio
import csv
import inspect
import io
import json
import logging
from argparse import Namespace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.cli import (
    add_output_option,
    add_verbose_option,
    atomic_write,
    atomic_write_json,
    cli_command,
    create_parser,
)
from src.database.models import BookMapping, SyncLog, User

logger = logging.getLogger(__name__)


class ExportError(Exception):
    """Raised when export operation fails."""


class ExportValidationError(ExportError):
    """Raised when export validation fails."""


def _get_db_session() -> AsyncSession:
    """Get a database session for export operations."""
    from src.database.session import AsyncSessionLocal

    return AsyncSessionLocal()


async def _maybe_await(value: Any) -> Any:
    """Await value when needed."""
    if inspect.isawaitable(value):
        return await value
    return value


def _serialize_datetime(dt: Any) -> str | None:
    """Serialize datetime to ISO format."""
    if dt is None:
        return None
    if hasattr(dt, "isoformat"):
        return dt.isoformat()
    return str(dt)


def _to_serializable(value: Any) -> Any:
    """Convert values to JSON-serializable primitives."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _sanitize_mapping_for_export(mapping: BookMapping) -> dict[str, Any]:
    """
    Sanitize book mapping for export, removing sensitive data.

    Args:
        mapping: BookMapping instance.

    Returns:
        Dictionary safe for export (no credentials/secrets).
    """
    return {
        "id": _to_serializable(mapping.id),
        "user_id": _to_serializable(mapping.user_id),
        "abs_library_item_id": _to_serializable(mapping.abs_library_item_id),
        "bookwyrm_book_id": _to_serializable(mapping.bookwyrm_book_id),
        "confidence_score": _to_serializable(mapping.confidence_score),
        "is_manual": _to_serializable(mapping.is_manual),
        "created_at": _serialize_datetime(mapping.created_at),
    }


def _sanitize_sync_log_for_export(log: SyncLog) -> dict[str, Any]:
    """
    Sanitize sync log for export, removing sensitive data.

    Args:
        log: SyncLog instance.

    Returns:
        Dictionary safe for export (no credentials/secrets).
    """
    return {
        "id": _to_serializable(log.id),
        "user_id": _to_serializable(log.user_id),
        "abs_library_item_id": _to_serializable(log.abs_library_item_id),
        "bookwyrm_book_id": _to_serializable(log.bookwyrm_book_id),
        "action": _to_serializable(log.action),
        "progress": _to_serializable(log.progress),
        "success": _to_serializable(log.success),
        "error_message": _to_serializable(log.error_message),
        "created_at": _serialize_datetime(log.created_at),
    }


async def _fetch_all_mappings(session: AsyncSession) -> list[dict[str, Any]]:
    """Fetch all book mappings from database."""
    stmt = select(BookMapping).order_by(BookMapping.created_at.desc())
    result = await _maybe_await(session.execute(stmt))
    mappings = result.scalars().all()
    return [_sanitize_mapping_for_export(m) for m in mappings]


async def _fetch_all_sync_logs(session: AsyncSession) -> list[dict[str, Any]]:
    """Fetch all sync logs from database."""
    stmt = select(SyncLog).order_by(SyncLog.created_at.desc())
    result = await _maybe_await(session.execute(stmt))
    logs = result.scalars().all()
    return [_sanitize_sync_log_for_export(l) for l in logs]


async def _fetch_aggregate_stats(session: AsyncSession) -> dict[str, Any]:
    """Fetch aggregate statistics from database."""
    from sqlalchemy import func

    user_count = await _maybe_await(session.scalar(select(func.count(User.id))))
    mapping_count = await _maybe_await(
        session.scalar(select(func.count(BookMapping.id)))
    )
    manual_mapping_count = await _maybe_await(
        session.scalar(
            select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(True))
        )
    )
    auto_mapping_count = await _maybe_await(
        session.scalar(
            select(func.count(BookMapping.id)).where(BookMapping.is_manual.is_(False))
        )
    )

    sync_log_count = await _maybe_await(session.scalar(select(func.count(SyncLog.id))))
    successful_syncs = await _maybe_await(
        session.scalar(select(func.count(SyncLog.id)).where(SyncLog.success.is_(True)))
    )
    failed_syncs = await _maybe_await(
        session.scalar(select(func.count(SyncLog.id)).where(SyncLog.success.is_(False)))
    )

    return {
        "generated_at": _serialize_datetime(datetime.now(UTC)),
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


def _mappings_to_csv(mappings: list[dict[str, Any]]) -> str:
    """Convert mappings to CSV format."""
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


def _sync_logs_to_csv(logs: list[dict[str, Any]]) -> str:
    """Convert sync logs to CSV format."""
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


def _validate_export_type(export_type: str) -> None:
    """Validate export type parameter."""
    valid_types = {"mappings", "sync-history", "stats", "all"}
    if export_type not in valid_types:
        raise ExportValidationError(
            f"Invalid export type '{export_type}'. "
            f"Valid types: {', '.join(sorted(valid_types))}"
        )


def _validate_format(format_type: str) -> None:
    """Validate export format parameter."""
    valid_formats = {"json", "csv"}
    if format_type not in valid_formats:
        raise ExportValidationError(
            f"Invalid format '{format_type}'. Valid formats: {', '.join(sorted(valid_formats))}"
        )


def _validate_output_for_type(
    output_path: str, export_type: str, export_format: str
) -> None:
    """Validate output path matches export type and format."""
    if export_type == "stats" and export_format == "csv":
        raise ExportValidationError("Stats export only supports JSON format")

    if export_type in {"mappings", "sync-history"} and export_format == "csv":
        if not output_path.endswith(".csv"):
            raise ExportValidationError(
                f"CSV export requires .csv extension, got: {output_path}"
            )
    elif export_format == "json":
        if not output_path.endswith(".json"):
            raise ExportValidationError(
                f"JSON export requires .json extension, got: {output_path}"
            )


async def _export_mappings(
    output_path: str, export_format: str, include_header: bool = True
) -> dict[str, Any]:
    """Export book mappings to file."""
    session = _get_db_session()
    try:
        mappings = await _fetch_all_mappings(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await _maybe_await(close_fn())

    if export_format == "json":
        data = {
            "export_type": "mappings",
            "count": len(mappings),
            "mappings": mappings,
        }
        atomic_write_json(data, output_path)
    elif export_format == "csv":
        csv_content = _mappings_to_csv(mappings)
        atomic_write(csv_content, output_path)

    return {"type": "mappings", "format": export_format, "count": len(mappings)}


async def _export_sync_history(output_path: str, export_format: str) -> dict[str, Any]:
    """Export sync history to file."""
    session = _get_db_session()
    try:
        logs = await _fetch_all_sync_logs(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await _maybe_await(close_fn())

    if export_format == "json":
        data = {
            "export_type": "sync_history",
            "count": len(logs),
            "logs": logs,
        }
        atomic_write_json(data, output_path)
    elif export_format == "csv":
        csv_content = _sync_logs_to_csv(logs)
        atomic_write(csv_content, output_path)

    return {"type": "sync_history", "format": export_format, "count": len(logs)}


async def _export_stats(output_path: str) -> dict[str, Any]:
    """Export aggregate statistics to JSON file."""
    session = _get_db_session()
    try:
        stats = await _fetch_aggregate_stats(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await _maybe_await(close_fn())

    atomic_write_json(stats, output_path)

    return {"type": "stats", "format": "json", "count": 1}


# Create parser at module level for registration
_export_parser = create_parser(
    "export",
    "Export mappings, sync history, and stats",
    aliases=["dump", "exp", "export-data"],
)
add_verbose_option(_export_parser)
add_output_option(_export_parser, default="export.json")

_export_parser.add_argument(
    "--type",
    type=str,
    default="mappings",
    choices=["mappings", "sync-history", "stats", "all"],
    help="Type of data to export (default: mappings)",
)
_export_parser.add_argument(
    "--format",
    type=str,
    default="json",
    choices=["json", "csv"],
    help="Export format (default: json). Note: CSV only for mappings and sync-history.",
)


@cli_command(
    "export",
    "Export mappings, sync history, and stats",
    aliases=["dump", "exp", "export-data"],
)
def export_data_cmd(args: Namespace) -> int:
    """
    Export data from Abs2Wyrm database.

    Supports exporting:
    - Book mappings (mappings between ABS library items and BookWyrm books)
    - Sync history (all sync operations with success/failure status)
    - Aggregate statistics (counts and success rates)

    Examples:
        abs2wyrm export --type mappings --format json --output data/mappings.json
        abs2wyrm export --type sync-history --format csv --output data/sync.csv
        abs2wyrm export --type stats --output data/stats.json
        abs2wyrm export --type all --output data/
    """
    verbose = getattr(args, "verbose", False)
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    export_type = getattr(args, "type", "mappings")
    export_format = getattr(args, "format", "json")
    output_path = getattr(args, "output", "export.json")

    try:
        _validate_export_type(export_type)
        _validate_format(export_format)

        if export_type == "stats" and export_format == "csv":
            raise ExportValidationError("Stats export only supports JSON format")

        results: list[dict[str, Any]] = []

        async def run_export() -> None:
            if export_type == "mappings":
                _validate_output_for_type(output_path, "mappings", export_format)
                result = await _export_mappings(output_path, export_format)
                results.append(result)
            elif export_type == "sync-history":
                _validate_output_for_type(output_path, "sync-history", export_format)
                result = await _export_sync_history(output_path, export_format)
                results.append(result)
            elif export_type == "stats":
                result = await _export_stats(output_path)
                results.append(result)
            elif export_type == "all":
                base_path = Path(output_path)
                if base_path.is_dir():
                    mappings_path = str(base_path / "mappings.json")
                    sync_path = str(base_path / "sync-history.json")
                    stats_path = str(base_path / "stats.json")
                else:
                    stem = base_path.stem
                    ext = base_path.suffix
                    parent = str(base_path.parent) or "."
                    mappings_path = f"{parent}/{stem}_mappings{ext}"
                    sync_path = f"{parent}/{stem}_sync_history{ext}"
                    stats_path = f"{parent}/{stem}_stats{ext}"

                result = await _export_mappings(mappings_path, "json")
                results.append(result)
                logger.info(f"Exported mappings to {mappings_path}")

                result = await _export_sync_history(sync_path, "json")
                results.append(result)
                logger.info(f"Exported sync history to {sync_path}")

                result = await _export_stats(stats_path)
                results.append(result)
                logger.info(f"Exported stats to {stats_path}")

        asyncio.run(run_export())

        for result in results:
            logger.info(
                f"Exported {result['type']} ({result['format']}): "
                f"{result['count']} records"
            )

        return 0

    except ExportValidationError as e:
        logger.error(f"Validation error: {e}")
        return 1
    except ExportError as e:
        logger.error(f"Export failed: {e}")
        return 1
    except Exception as e:
        logger.exception(f"Unexpected error during export: {e}")
        return 1


async def export_mappings(
    output_path: str,
    format_type: str = "json",
    user_id: int | None = None,
) -> dict[str, Any]:
    """Programmatic mappings export for integration tests."""
    _ = user_id
    result = await _export_mappings(output_path, format_type)
    return {
        "success": True,
        **result,
        "exported_at": datetime.now(UTC).isoformat(),
    }


async def export_sync_logs(
    output_path: str,
    user_id: int | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Programmatic sync-log export for integration tests."""
    _ = user_id
    _ = limit
    result = await _export_sync_history(output_path, "json")

    data = json.loads(Path(output_path).read_text(encoding="utf-8"))
    normalized = {
        "sync_logs": data.get("logs", []),
        "exported_at": datetime.now(UTC).isoformat(),
    }
    atomic_write_json(normalized, output_path)
    return {"success": True, **result}

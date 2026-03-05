"""
Export command for Abs2Wyrm CLI.

Provides export functionality for mappings, sync history, and aggregate stats.
"""

import asyncio
import json
import logging
from argparse import Namespace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.cli import (
    add_output_option,
    add_verbose_option,
    atomic_write,
    atomic_write_json,
    cli_command,
    create_parser,
)
from src.cli.commands.export_helpers import (
    fetch_aggregate_stats,
    fetch_all_mappings,
    fetch_all_sync_logs,
    mappings_to_csv,
    maybe_await,
    sync_logs_to_csv,
)

logger = logging.getLogger(__name__)


class ExportError(Exception):
    """Raised when export operation fails."""


class ExportValidationError(ExportError):
    """Raised when export validation fails."""


def _get_db_session() -> AsyncSession:
    """Get a database session for export operations."""
    from src.database.session import AsyncSessionLocal

    return AsyncSessionLocal()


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


async def _export_mappings(output_path: str, export_format: str) -> dict[str, Any]:
    """Export book mappings to file."""
    session = _get_db_session()
    try:
        mappings = await fetch_all_mappings(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await maybe_await(close_fn())

    if export_format == "json":
        data = {
            "export_type": "mappings",
            "count": len(mappings),
            "mappings": mappings,
        }
        atomic_write_json(data, output_path)
    elif export_format == "csv":
        csv_content = mappings_to_csv(mappings)
        atomic_write(csv_content, output_path)

    return {"type": "mappings", "format": export_format, "count": len(mappings)}


async def _export_sync_history(output_path: str, export_format: str) -> dict[str, Any]:
    """Export sync history to file."""
    session = _get_db_session()
    try:
        logs = await fetch_all_sync_logs(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await maybe_await(close_fn())

    if export_format == "json":
        data = {
            "export_type": "sync_history",
            "count": len(logs),
            "logs": logs,
        }
        atomic_write_json(data, output_path)
    elif export_format == "csv":
        csv_content = sync_logs_to_csv(logs)
        atomic_write(csv_content, output_path)

    return {"type": "sync_history", "format": export_format, "count": len(logs)}


async def _export_stats(output_path: str) -> dict[str, Any]:
    """Export aggregate statistics to JSON file."""
    session = _get_db_session()
    try:
        stats = await fetch_aggregate_stats(session)
    finally:
        close_fn = getattr(session, "close", None)
        if close_fn is not None:
            await maybe_await(close_fn())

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

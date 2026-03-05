"""Shared helpers for backup and restore CLI commands."""

from __future__ import annotations

import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from src.cli.io_utils import PathValidationError, ensure_directory, validate_output_path

logger = logging.getLogger(__name__)

BACKUP_FILE_GLOB = "abs2wyrm_backup_*.db"


def get_sqlite_database_path(unsupported_message: str) -> Path:
    """Get SQLite database path from DATABASE_URL or default value."""
    db_url = os.getenv("DATABASE_URL") or "sqlite+aiosqlite:///data/sync.db"
    if "sqlite" in db_url.lower():
        path_part = db_url.split("///")[-1]
        return Path(path_part)
    raise ValueError(unsupported_message)


def verify_sqlite_integrity(path: Path, include_quick_check: bool = False) -> bool:
    """Verify SQLite file integrity with PRAGMA checks."""
    try:
        import sqlite3

        conn = sqlite3.connect(str(path))
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check")
        integrity_result = cursor.fetchone()

        quick_result: tuple[str] | None = None
        if include_quick_check:
            cursor.execute("PRAGMA quick_check")
            quick_result = cursor.fetchone()

        conn.close()

        if integrity_result and integrity_result[0] == "ok":
            if include_quick_check:
                return bool(quick_result and quick_result[0] == "ok")
            return True
        return False
    except Exception as exc:  # pragma: no cover - defensive logging path
        logger.error("Failed to verify SQLite integrity for %s: %s", path, exc)
        return False


def get_backup_age_days(backup_path: Path) -> int:
    """Get backup file age in days."""
    try:
        stat = backup_path.stat()
        modified = datetime.fromtimestamp(stat.st_mtime)
        return (datetime.now() - modified).days
    except (OSError, ValueError):
        return 0


def cleanup_old_backups(backup_dir: Path, retention_days: int) -> int:
    """Remove backup files older than retention period."""
    if not backup_dir.exists():
        return 0

    removed_count = 0
    for backup_file in backup_dir.glob(BACKUP_FILE_GLOB):
        age = get_backup_age_days(backup_file)
        if age > retention_days:
            try:
                backup_file.unlink()
                removed_count += 1
                logger.info(
                    "Removed old backup: %s (age: %s days)", backup_file.name, age
                )
            except OSError as exc:
                logger.warning("Failed to remove old backup %s: %s", backup_file, exc)

    return removed_count


def list_backups(backup_dir: Path) -> list[dict[str, Any]]:
    """List known backup files and metadata."""
    if not backup_dir.exists():
        logger.warning("Backup directory does not exist: %s", backup_dir)
        return []

    backups: list[dict[str, Any]] = []
    for backup_file in sorted(backup_dir.glob(BACKUP_FILE_GLOB)):
        try:
            stat = backup_file.stat()
            mtime = datetime.fromtimestamp(stat.st_mtime)
            backups.append(
                {
                    "name": backup_file.name,
                    "path": str(backup_file),
                    "size": stat.st_size,
                    "mtime": mtime.isoformat(),
                }
            )
        except OSError as exc:
            logger.warning("Could not read backup file %s: %s", backup_file, exc)

    return backups


def print_backup_list(backups: list[dict[str, Any]]) -> None:
    """Print formatted backup listing."""
    if not backups:
        print("No backups found")
        return

    print("\nAvailable backups:")
    print("-" * 80)
    for index, backup in enumerate(backups, 1):
        size = int(backup.get("size", 0))
        size_kb = size / 1024.0
        print(
            f"{index}. {backup['name']}\n"
            f"   Size: {size_kb:.1f} KB | Modified: {backup['mtime']}\n"
        )


def resolve_backup_directory(path_arg: str, strict_existing_dir: bool) -> Path:
    """Resolve and validate backup directory path."""
    if strict_existing_dir:
        try:
            return validate_output_path(path_arg, must_be_dir=True)
        except PathValidationError:
            target_dir = validate_output_path(path_arg)
            return ensure_directory(str(target_dir))

    backup_dir = validate_output_path(path_arg)
    if not backup_dir.exists():
        return ensure_directory(str(backup_dir))
    return backup_dir


def resolve_backup_file(backup_file_arg: str, backup_dir: Path) -> Path | None:
    """Resolve backup file from absolute path or backup directory."""
    try:
        return validate_output_path(backup_file_arg, must_exist=True, must_be_file=True)
    except PathValidationError:
        # Validate filename doesn't contain traversal sequences before joining
        if ".." in backup_file_arg or "/" in backup_file_arg or "\\" in backup_file_arg:
            return None
        backup_search = backup_dir / backup_file_arg
        if backup_search.exists():
            return backup_search
        return None

"""
Backup command for Abs2Wyrm.

Provides safe SQLite backup creation with timestamped filenames,
retention cleanup, and optional scheduled execution modes.
"""

import logging
import os
import shutil
import signal
import sys
import time
from argparse import Namespace
from datetime import datetime
from pathlib import Path
from typing import Any

from src.cli.io_utils import (
    PathValidationError,
    ensure_directory,
    validate_output_path,
)
from src.cli.registry import (
    add_dry_run_option,
    add_output_option,
    add_verbose_option,
    cli_command,
    create_parser,
)

logger = logging.getLogger(__name__)

DEFAULT_BACKUP_DIR = "./data/backups"
DEFAULT_RETENTION_DAYS = 7
BACKUP_FILENAME_FORMAT = "abs2wyrm_backup_%Y%m%d_%H%M%S_%f.db"

_schedule_intervals: dict[str, int] = {
    "hourly": 3600,
    "daily": 86400,
    "weekly": 604800,
}


def _get_database_path() -> Path:
    """Get the current database file path from environment or default."""
    db_url = os.getenv("DATABASE_URL") or "sqlite+aiosqlite:///data/sync.db"
    if "sqlite" in db_url.lower():
        path_part = db_url.split("///")[-1]
        return Path(path_part)
    raise ValueError("Non-SQLite databases are not supported for backup")


def _generate_backup_filename() -> str:
    """Generate a timestamped backup filename."""
    return datetime.now().strftime(BACKUP_FILENAME_FORMAT)


def _get_backup_age_days(backup_path: Path) -> int:
    """Get the age of a backup file in days."""
    try:
        stat = backup_path.stat()
        mtime = datetime.fromtimestamp(stat.st_mtime)
        return (datetime.now() - mtime).days
    except (OSError, ValueError):
        return 0


def _cleanup_old_backups(backup_dir: Path, retention_days: int) -> int:
    """
    Remove backups older than retention_days.

    Args:
        backup_dir: Directory containing backups.
        retention_days: Number of days to retain backups.

    Returns:
        Number of backups removed.
    """
    if not backup_dir.exists():
        return 0

    removed_count = 0
    for backup_file in backup_dir.glob("abs2wyrm_backup_*.db"):
        age = _get_backup_age_days(backup_file)
        if age > retention_days:
            try:
                backup_file.unlink()
                removed_count += 1
                logger.info(f"Removed old backup: {backup_file.name} (age: {age} days)")
            except OSError as e:
                logger.warning(f"Failed to remove old backup {backup_file}: {e}")

    return removed_count


def _verify_sqlite_backup(backup_path: Path) -> bool:
    """
    Verify SQLite backup integrity using integrity_check PRAGMA.

    Args:
        backup_path: Path to the backup file.

    Returns:
        True if integrity check passes, False otherwise.
    """
    try:
        import sqlite3

        conn = sqlite3.connect(str(backup_path))
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check")
        result = cursor.fetchone()
        conn.close()

        if result and result[0] == "ok":
            logger.debug(f"Backup integrity check passed: {backup_path.name}")
            return True

        logger.error(f"Backup integrity check failed: {backup_path.name} - {result}")
        return False
    except Exception as e:
        logger.error(f"Failed to verify backup integrity: {e}")
        return False


def _create_backup(backup_dir: Path, dry_run: bool = False) -> Path | None:
    """
    Create a SQLite backup of the database.

    Args:
        backup_dir: Directory to store the backup.
        dry_run: If True, only log actions without creating backup.

    Returns:
        Path to the created backup file, or None if dry_run.
    """
    db_path = _get_database_path()

    if not db_path.exists():
        logger.error(f"Database file not found: {db_path}")
        return None

    ensure_directory(str(backup_dir))

    backup_filename = _generate_backup_filename()
    backup_path = backup_dir / backup_filename

    if dry_run:
        logger.info(f"[DRY RUN] Would create backup: {backup_path}")
        return None

    try:
        import sqlite3

        source = sqlite3.connect(str(db_path))
        target = sqlite3.connect(str(backup_path))
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()

        shutil.copystat(str(db_path), str(backup_path), follow_symlinks=True)
        logger.info(f"Backup created: {backup_path.name}")

        if _verify_sqlite_backup(backup_path):
            logger.info(f"Backup verified: {backup_path.name}")
            return backup_path

        logger.warning(f"Backup created but verification failed: {backup_path.name}")
        backup_path.unlink()
        return None

    except OSError as e:
        logger.error(f"Failed to create backup: {e}")
        return None


def _run_scheduled_backup(
    backup_dir: Path,
    schedule: str,
    retention_days: int,
    dry_run: bool,
    verbose: bool,
) -> None:
    """
    Run backup in scheduled mode with a forever loop.

    Args:
        backup_dir: Directory to store backups.
        schedule: Schedule type (hourly, daily, weekly).
        retention_days: Days to retain backups.
        dry_run: If True, only log actions.
        verbose: Enable verbose logging.
    """
    interval = _schedule_intervals.get(schedule)
    if not interval:
        logger.error(f"Invalid schedule: {schedule}")
        return

    logger.info(f"Starting scheduled backup mode: {schedule} (interval: {interval}s)")

    shutdown_requested = False

    def signal_handler(signum: int, frame: Any) -> None:
        nonlocal shutdown_requested
        logger.info("Shutdown signal received, finishing current backup...")
        shutdown_requested = True

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    while not shutdown_requested:
        start_time = time.time()

        _create_backup(backup_dir, dry_run)
        _cleanup_old_backups(backup_dir, retention_days)

        elapsed = time.time() - start_time
        sleep_time = max(0, interval - elapsed)

        if sleep_time > 0:
            logger.debug(f"Next backup in {sleep_time:.0f} seconds")
            for _ in range(int(sleep_time)):
                if shutdown_requested:
                    break
                time.sleep(1)

    logger.info("Scheduled backup loop ended")


# Create parser at module level for registration
_backup_parser = create_parser(
    "backup",
    "Create database backup",
    aliases=["bak"],
)
add_verbose_option(_backup_parser)
add_output_option(_backup_parser, default=DEFAULT_BACKUP_DIR)
add_dry_run_option(_backup_parser)

_backup_parser.add_argument(
    "--retention-days",
    type=int,
    default=DEFAULT_RETENTION_DAYS,
    help=f"Number of days to retain backups (default: {DEFAULT_RETENTION_DAYS})",
)
_backup_parser.add_argument(
    "--schedule",
    choices=["hourly", "daily", "weekly"],
    help="Run in scheduled mode (forever loop)",
)
_backup_parser.add_argument(
    "--no-cleanup",
    action="store_true",
    help="Skip retention cleanup after backup",
)


def _parse_args(args: list[str] | None = None) -> Namespace:
    """Parse command-line arguments."""
    if args is None:
        return _backup_parser.parse_args()
    if len(args) == 0:
        return _backup_parser.parse_args(sys.argv[1:])
    return _backup_parser.parse_args(args)


@cli_command("backup", "Create database backup", aliases=["bak"])
def backup_data_cmd(args: Namespace) -> int:
    """
    Create a backup of the SQLite database.

    Supports timestamped filenames, retention cleanup, and scheduled execution.
    """
    verbose = getattr(args, "verbose", False)
    dry_run = getattr(args, "dry_run", False)
    output_dir = getattr(args, "output", DEFAULT_BACKUP_DIR)
    retention_days = getattr(args, "retention_days", DEFAULT_RETENTION_DAYS)
    schedule = getattr(args, "schedule", None)
    no_cleanup = getattr(args, "no_cleanup", False)

    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if retention_days < 1:
        logger.error("Retention days must be at least 1")
        return 1

    try:
        backup_dir = validate_output_path(output_dir, must_be_dir=True)
    except PathValidationError:
        try:
            backup_dir = validate_output_path(output_dir)
            backup_dir = ensure_directory(str(backup_dir))
        except PathValidationError as e:
            logger.error(f"Invalid backup directory: {e}")
            return 1

    logger.info(f"Backup directory: {backup_dir}")
    logger.info(f"Retention: {retention_days} days")

    if schedule:
        _run_scheduled_backup(
            backup_dir=backup_dir,
            schedule=schedule,
            retention_days=retention_days,
            dry_run=dry_run,
            verbose=verbose,
        )
        return 0

    backup_path = _create_backup(backup_dir, dry_run)

    if backup_path is None and not dry_run:
        logger.error("Backup failed")
        return 1

    if not no_cleanup:
        removed = _cleanup_old_backups(backup_dir, retention_days)
        if removed > 0:
            logger.info(f"Cleaned up {removed} old backup(s)")

    return 0


def main() -> int:
    """Entry point for backup command."""
    parsed = _parse_args()
    return backup_data_cmd(parsed)


def cleanup_old_backups(backup_dir: str, retention_days: int) -> int:
    """Public helper for integration tests and programmatic use."""
    return _cleanup_old_backups(Path(backup_dir), retention_days)


async def create_backup(output_path: str, include_logs: bool = True) -> dict[str, Any]:
    """Create a database backup for programmatic/integration usage."""
    _ = include_logs
    target = Path(output_path)
    backup_dir = target.parent if target.parent != Path("") else Path(".")
    ensure_directory(str(backup_dir))

    created = _create_backup(backup_dir, dry_run=False)
    if created is None:
        return {"success": False, "path": output_path}

    if created != target:
        shutil.move(str(created), str(target))

    return {"success": True, "path": str(target)}


if __name__ == "__main__":
    sys.exit(main())

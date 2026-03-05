"""
Restore command for Abs2Wyrm.

Provides database restore with integrity verification,
safety backup option, and explicit confirmation for destructive operations.
"""

import logging
import os
import shutil
import sys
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
    add_verbose_option,
    cli_command,
    create_parser,
)

logger = logging.getLogger(__name__)

DEFAULT_BACKUP_DIR = "./data/backups"
RESTORE_MANIFEST_FILENAME = "restore_manifest.json"
SAFETY_BACKUP_PREFIX = "pre_restore_backup_"


def _get_database_path() -> Path:
    """Get the current database file path from environment or default."""
    db_url = os.getenv("DATABASE_URL") or "sqlite+aiosqlite:///data/sync.db"
    if "sqlite" in db_url.lower():
        path_part = db_url.split("///")[-1]
        return Path(path_part)
    raise ValueError("Non-SQLite databases are not supported for restore")


def _verify_sqlite_integrity(db_path: Path) -> bool:
    """
    Verify SQLite database integrity using integrity_check PRAGMA.

    Args:
        db_path: Path to the database file.

    Returns:
        True if integrity check passes, False otherwise.
    """
    try:
        import sqlite3

        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check")
        result = cursor.fetchone()
        cursor.execute("PRAGMA quick_check")
        quick_result = cursor.fetchone()
        conn.close()

        if result and result[0] == "ok" and quick_result and quick_result[0] == "ok":
            logger.debug(f"Database integrity check passed: {db_path.name}")
            return True

        logger.error(
            f"Database integrity check failed: {db_path.name} - "
            f"integrity_check: {result}, quick_check: {quick_result}"
        )
        return False
    except Exception as e:
        logger.error(f"Failed to verify database integrity: {e}")
        return False


def _verify_backup_integrity(backup_path: Path) -> bool:
    """
    Verify backup file integrity.

    Args:
        backup_path: Path to the backup file.

    Returns:
        True if backup is valid, False otherwise.
    """
    try:
        import sqlite3

        if not backup_path.exists():
            logger.error(f"Backup file does not exist: {backup_path}")
            return False

        if backup_path.stat().st_size == 0:
            logger.error(f"Backup file is empty: {backup_path}")
            return False

        conn = sqlite3.connect(str(backup_path))
        cursor = conn.cursor()

        cursor.execute("PRAGMA integrity_check")
        result = cursor.fetchone()

        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = cursor.fetchall()

        conn.close()

        if result and result[0] == "ok":
            logger.info(
                f"Backup integrity verified: {backup_path.name} ({len(tables)} tables)"
            )
            return True

        logger.error(f"Backup integrity check failed: {backup_path.name}")
        return False

    except Exception as e:
        logger.error(f"Failed to verify backup: {e}")
        return False


def _create_safety_backup(db_path: Path) -> Path | None:
    """
    Create a safety backup before restore.

    Args:
        db_path: Path to the current database.

    Returns:
        Path to the safety backup, or None if current db doesn't exist.
    """
    if not db_path.exists():
        logger.info("No existing database to backup (fresh restore)")
        return None

    timestamp = Path(db_path).stem + "_" + Path(db_path).suffix.replace(".", "")
    safety_name = (
        f"{SAFETY_BACKUP_PREFIX}{timestamp}_{int(os.stat(db_path).st_mtime)}.db"
    )
    safety_path = db_path.parent / safety_name

    try:
        shutil.copy2(str(db_path), str(safety_path))
        logger.info(f"Safety backup created: {safety_path.name}")
        return safety_path
    except OSError as e:
        logger.error(f"Failed to create safety backup: {e}")
        return None


def _restore_database(backup_path: Path, db_path: Path, force: bool = False) -> bool:
    """
    Restore database from backup.

    Args:
        backup_path: Path to the backup file.
        db_path: Path to restore to.
        force: Skip confirmation prompts.

    Returns:
        True if restore successful, False otherwise.
    """
    if not _verify_backup_integrity(backup_path):
        logger.error("Backup verification failed, aborting restore")
        return False

    if not force:
        response = input(
            "This will replace the current database. Are you sure? (yes/no): "
        )
        if response.lower() != "yes":
            logger.info("Restore cancelled by user")
            return False

    if db_path.exists():
        safety_backup = _create_safety_backup(db_path)
        if safety_backup is None and db_path.exists():
            logger.warning("Could not create safety backup, proceeding anyway")

    try:
        ensure_dir = db_path.parent
        ensure_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy2(str(backup_path), str(db_path))
        logger.info(f"Database restored from: {backup_path.name}")

        if _verify_sqlite_integrity(db_path):
            logger.info("Restored database integrity verified")
            return True

        logger.warning("Restore completed but integrity check failed")
        return False

    except OSError as e:
        logger.error(f"Failed to restore database: {e}")
        return False


def _list_backups(backup_dir: Path) -> list[dict[str, Any]]:
    """
    List available backups in the backup directory.

    Args:
        backup_dir: Directory containing backups.

    Returns:
        List of backup file info dictionaries.
    """
    if not backup_dir.exists():
        logger.warning(f"Backup directory does not exist: {backup_dir}")
        return []

    backups = []
    for backup_file in sorted(backup_dir.glob("abs2wyrm_backup_*.db")):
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
        except OSError as e:
            logger.warning(f"Could not read backup file {backup_file}: {e}")

    return backups


# Create parser at module level for registration
_restore_parser = create_parser(
    "restore",
    "Restore database from backup",
    aliases=["rest"],
)
add_verbose_option(_restore_parser)

_restore_parser.add_argument(
    "backup_file",
    nargs="?",
    type=str,
    help="Path to backup file to restore",
)
_restore_parser.add_argument(
    "--backup-dir",
    type=str,
    default=DEFAULT_BACKUP_DIR,
    help=f"Backup directory to search for backups (default: {DEFAULT_BACKUP_DIR})",
)
_restore_parser.add_argument(
    "--list",
    action="store_true",
    help="List available backups",
)
_restore_parser.add_argument(
    "--safety-backup",
    action="store_true",
    default=True,
    help="Create safety backup before restore (default: True)",
)
_restore_parser.add_argument(
    "--no-safety-backup",
    action="store_true",
    help="Skip safety backup creation",
)
_restore_parser.add_argument(
    "--force",
    action="store_true",
    help="Force restore without confirmation (DANGEROUS)",
)
_restore_parser.add_argument(
    "--verify-only",
    action="store_true",
    help="Only verify backup integrity without restoring",
)


def _parse_args(args: list[str] | None = None) -> Namespace:
    """Parse command-line arguments."""
    if args is None:
        return _restore_parser.parse_args()
    if len(args) == 0:
        return _restore_parser.parse_args(sys.argv[1:])
    return _restore_parser.parse_args(args)


def _print_backup_list(backups: list[dict[str, Any]]) -> None:
    """Print formatted list of backups."""
    if not backups:
        print("No backups found")
        return

    print("\nAvailable backups:")
    print("-" * 80)
    for i, backup in enumerate(backups, 1):
        size = int(backup.get("size", 0))
        size_kb = size / float(1024)
        print(
            f"{i}. {backup['name']}\n"
            f"   Size: {size_kb:.1f} KB | Modified: {backup['mtime']}\n"
        )


@cli_command("restore", "Restore database from backup", aliases=["rest"])
def restore_data_cmd(args: Namespace) -> int:
    """
    Restore database from a backup file.

    Provides integrity verification, safety backup creation,
    and explicit confirmation for destructive operations.
    """
    verbose = getattr(args, "verbose", False)
    backup_file_arg = getattr(args, "backup_file", None)
    backup_dir_arg = getattr(args, "backup_dir", DEFAULT_BACKUP_DIR)
    list_backups = getattr(args, "list", False)
    safety_backup = getattr(args, "safety_backup", True) and not getattr(
        args, "no_safety_backup", False
    )
    force = getattr(args, "force", False)
    verify_only = getattr(args, "verify_only", False)

    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    try:
        backup_dir = validate_output_path(backup_dir_arg)
        if not backup_dir.exists():
            backup_dir = ensure_directory(str(backup_dir))
    except PathValidationError as e:
        logger.error(f"Invalid backup directory: {e}")
        return 1

    if list_backups:
        backups = _list_backups(backup_dir)
        _print_backup_list(backups)
        return 0

    if not backup_file_arg:
        logger.error("No backup file specified. Use --list to see available backups.")
        logger.error("Usage: restore <backup_file> [--force]")
        return 1

    try:
        backup_path = validate_output_path(
            backup_file_arg, must_exist=True, must_be_file=True
        )
    except PathValidationError:
        backup_search = backup_dir / backup_file_arg
        if backup_search.exists():
            backup_path = backup_search
        else:
            backup_path = None

    if not backup_path or not backup_path.exists():
        logger.error(f"Backup file not found: {backup_file_arg}")
        logger.info(f"Searched in: {backup_dir}")
        return 1

    logger.info(f"Backup file: {backup_path}")

    if verify_only:
        logger.info("Running integrity verification only...")
        if _verify_backup_integrity(backup_path):
            print(f"\n✓ Backup integrity verified: {backup_path.name}")
            return 0
        print(f"\n✗ Backup integrity check FAILED: {backup_path.name}")
        return 1

    if not safety_backup:
        logger.warning("Safety backup is DISABLED")

    if not force:
        print("\n" + "!" * 60)
        print("WARNING: This is a DESTRUCTIVE operation")
        print("!" * 60)
        print("\nYou are about to restore the database from:")
        print(f"  {backup_path.name}")
        print("\nThis will REPLACE your current database!")

        if not safety_backup:
            print("\n⚠️  SAFETY BACKUP IS DISABLED - you will not be able to undo this!")

        print("\nTo confirm, type: yes")
        response = input("> ")

        if response.lower() != "yes":
            print("\nRestore cancelled.")
            return 1

    db_path = _get_database_path()
    logger.info(f"Restoring to: {db_path}")

    success = _restore_database(backup_path, db_path, force=force)

    if success:
        print("\n✓ Restore completed successfully")
        return 0
    print("\n✗ Restore failed - see logs for details")
    return 1


def main() -> int:
    """Entry point for restore command."""
    parsed = _parse_args()
    return restore_data_cmd(parsed)


async def restore_backup(
    backup_path: str, skip_confirm: bool = False
) -> dict[str, Any]:
    """Restore backup for programmatic/integration usage."""
    db_path = _get_database_path()
    success = _restore_database(Path(backup_path), db_path, force=skip_confirm)
    return {"success": success, "path": str(db_path)}


if __name__ == "__main__":
    sys.exit(main())

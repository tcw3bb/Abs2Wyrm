#!/usr/bin/env python3
"""
Manual sync script for finished audiobooks.

Syncs all finished books from Audiobookshelf to BookWyrm with optional date filtering.
Automatically creates books in BookWyrm if they don't exist.

Usage:
    python sync_finished_books.py [--user-id=1] [--period=year|month|all] [--dry-run] [--force]

Examples:
    # Sync books finished in last year (default)
    python sync_finished_books.py

    # Sync books finished in last month
    python sync_finished_books.py --period=month

    # Sync ALL finished books ever
    python sync_finished_books.py --period=all

    # Preview what would happen (no changes)
    python sync_finished_books.py --dry-run

    # Skip confirmation prompt
    python sync_finished_books.py --force
"""

import asyncio
import logging
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

# Add src to path for imports
sys.path.insert(0, "/app")

from sqlalchemy import select

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.config import get_settings
from src.database.models import BookMapping, User
from src.database.session import get_db_context
from src.matching import BookMatcher
from src.sync.mapping_manager import MappingManager
from src.sync.pause_detector import PauseDetector
from src.sync.progress_syncer import ProgressSyncer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)
logger = logging.getLogger(__name__)

# Suppress debug logs from other modules
logging.getLogger("src").setLevel(logging.WARNING)
logging.getLogger("aiohttp").setLevel(logging.WARNING)
logging.getLogger("engineio").setLevel(logging.WARNING)
logging.getLogger("socketio").setLevel(logging.WARNING)


def parse_args() -> dict[str, Any]:
    """Parse command line arguments."""
    args = {
        "user_id": None,
        "period": "year",
        "dry_run": False,
        "force": False,
    }

    for arg in sys.argv[1:]:
        if arg.startswith("--user-id="):
            args["user_id"] = int(arg.split("=")[1])
        elif arg.startswith("--period="):
            period = arg.split("=")[1]
            if period not in ["year", "month", "all"]:
                logger.error(f"Invalid period: {period}. Must be: year, month, or all")
                sys.exit(1)
            args["period"] = period
        elif arg == "--dry-run":
            args["dry_run"] = True
        elif arg == "--force":
            args["force"] = True
        elif arg in ["--help", "-h"]:
            print(__doc__)
            sys.exit(0)
        else:
            logger.error(f"Unknown argument: {arg}")
            print(__doc__)
            sys.exit(1)

    return args


def filter_by_date_range(
    media_progress: list[dict[str, Any]], period: str
) -> list[dict[str, Any]]:
    """Filter books by date range based on finishedAt timestamp."""
    finished_books = [item for item in media_progress if item.get("isFinished", False)]

    if period == "all":
        return finished_books

    # Calculate cutoff timestamp (milliseconds)
    if period == "month":
        cutoff_date = datetime.now(UTC) - timedelta(days=30)
    else:  # year
        cutoff_date = datetime.now(UTC) - timedelta(days=365)

    cutoff_ms = int(cutoff_date.timestamp() * 1000)

    # Filter by finishedAt timestamp (handle None values)
    return [
        item
        for item in finished_books
        if item.get("finishedAt") is not None and item.get("finishedAt") >= cutoff_ms
    ]


def print_header(period: str, dry_run: bool) -> None:
    """Print script header."""
    period_text = {
        "year": "Last Year",
        "month": "Last Month",
        "all": "All Time",
    }

    logger.info("🔄 Manual Sync: Finished Books")
    if dry_run:
        logger.info("   [DRY RUN MODE - No changes will be made]")
    logger.info("━" * 60)
    logger.info(f"Period: {period_text[period]}")
    logger.info("")


async def get_existing_mappings(
    session: Any, user_id: int, book_ids: list[str]
) -> set[str]:
    """Query database for books that already have mappings."""
    if not book_ids:
        return set()

    stmt = select(BookMapping.abs_library_item_id).where(
        BookMapping.user_id == user_id,
        BookMapping.abs_library_item_id.in_(book_ids),
    )
    result = await session.execute(stmt)
    existing = result.scalars().all()
    return set(existing)


async def fetch_abs_progress(abs_client: AudiobookshelfClient) -> list[dict[str, Any]]:
    """Fetch ALL progress data from Audiobookshelf (unfiltered)."""
    await abs_client.connect()
    session = await abs_client._get_http_session()

    headers = {"Authorization": f"Bearer {abs_client._token}"}

    async with session.get(f"{abs_client.base_url}/api/me", headers=headers) as resp:
        resp.raise_for_status()
        data = await resp.json()
        return data.get("mediaProgress", [])


async def analyze_books(
    session: Any,
    abs_client: AudiobookshelfClient,
    bookwyrm_client: BookWyrmClient,
    user_id: int,
    finished_books: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze which books need syncing and which need creation."""
    book_ids = [item["libraryItemId"] for item in finished_books]
    existing_mappings = await get_existing_mappings(session, user_id, book_ids)

    needs_sync = []
    already_synced = []

    for item in finished_books:
        lib_id = item["libraryItemId"]
        if lib_id in existing_mappings:
            already_synced.append(item)
        else:
            needs_sync.append(item)

    # Estimate how many might need creation (those without mappings)
    # We can't know for sure without trying to match, but this gives an estimate
    needs_creation_estimate = len(needs_sync)

    return {
        "total": len(finished_books),
        "already_synced": len(already_synced),
        "needs_sync": len(needs_sync),
        "needs_creation_estimate": needs_creation_estimate,
        "books_to_sync": needs_sync,
    }


def print_analysis(analysis: dict[str, Any], period: str) -> None:
    """Print analysis of what will be synced."""
    logger.info("📊 Analysis:")
    logger.info(f"   • Found {analysis['total']} finished books")
    logger.info(f"   • {analysis['already_synced']} already synced (will skip)")
    logger.info(f"   • {analysis['needs_sync']} need syncing")

    if analysis["needs_creation_estimate"] > 0:
        logger.info("")
        logger.info(
            f"⚠️  Up to {analysis['needs_creation_estimate']} books may need creation in BookWyrm"
        )
        logger.info(
            "   (approval mode will be temporarily set to 'none' for this sync)"
        )

    logger.info("")


def confirm_sync(force: bool) -> bool:
    """Prompt user to confirm sync operation."""
    if force:
        return True

    try:
        response = input("Continue? [Y/n]: ").strip().lower()
        return response in ["", "y", "yes"]
    except (EOFError, KeyboardInterrupt):
        logger.info("\n❌ Sync cancelled by user")
        return False


async def sync_book(
    user_id: int,
    progress_item: dict[str, Any],
    abs_client: AudiobookshelfClient,
    bookwyrm_client: BookWyrmClient,
    book_matcher: BookMatcher,
    session: Any,
    dry_run: bool,
) -> tuple[bool, str]:
    """
    Sync a single book to BookWyrm.

    Returns:
        (success: bool, status: str) - success flag and status message
    """
    library_item_id = progress_item["libraryItemId"]

    try:
        # Fetch book metadata
        try:
            metadata = await abs_client.get_library_metadata(library_item_id)
            abs_book = metadata.model_dump()
        except Exception as e:
            return False, f"Failed to fetch metadata: {e}"

        if dry_run:
            return True, "Would sync (dry-run)"

        # Create mapping manager and progress syncer
        mapping_manager = MappingManager(
            bookwyrm_client, book_matcher, session, audiobookshelf_client=abs_client
        )
        pause_detector = PauseDetector(
            inactivity_threshold=0,  # Bypass pause detection for manual sync
            progress_delta_threshold=0.0,
            min_sync_interval=0,
        )
        syncer = ProgressSyncer(
            bookwyrm_client=bookwyrm_client,
            book_matcher=book_matcher,
            pause_detector=pause_detector,
            db_session=session,
            audiobookshelf_client=abs_client,
            auto_add_threshold=0.90,
        )

        # Get or create mapping (handles book creation automatically)
        mapping = await mapping_manager.get_or_create_mapping(
            user_id=user_id,
            abs_book=abs_book,
            start_date=None,
        )

        if not mapping:
            return False, "No mapping created (book creation disabled or failed)"

        # Sync progress to BookWyrm
        success = await syncer.sync_progress(
            user_id=user_id,
            abs_book=abs_book,
            current_time=progress_item.get("currentTime", 0),
            duration=progress_item.get("duration", 1),
            is_finished=True,
            started_at=progress_item.get("startedAt"),
            finished_at=progress_item.get("finishedAt"),
        )

        if success:
            return True, "Synced successfully"
        return True, "Skipped (already synced)"

    except Exception as e:
        logger.error(f"   Error: {e}")
        return False, f"Failed: {e}"


async def run_sync(
    user_id: int,
    period: str,
    dry_run: bool,
    force: bool,
) -> None:
    """Main sync execution."""
    settings = get_settings()

    # Verify book creation is enabled
    if not settings.enable_book_create:
        logger.error("❌ Book creation is disabled (ENABLE_BOOK_CREATE=false)")
        logger.error("   Enable it in your .env file to use this script")
        sys.exit(1)

    print_header(period, dry_run)

    async with get_db_context() as session:
        # Get user
        if user_id is None:
            # Get first user
            stmt = select(User).limit(1)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()
            if not user:
                logger.error("❌ No users found in database")
                sys.exit(1)
            user_id = user.id
        else:
            user = await session.get(User, user_id)
            if not user:
                logger.error(f"❌ User {user_id} not found")
                sys.exit(1)

        logger.info(f"User: {user.username} (ID: {user_id})")
        logger.info("")

        # Create clients
        logger.info("📚 Connecting to Audiobookshelf...")
        abs_client = AudiobookshelfClient.from_user(user, settings.abs_url)

        logger.info("📚 Connecting to BookWyrm...")
        bookwyrm_client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)
        await bookwyrm_client.session.initialize()

        try:
            # Fetch progress data
            logger.info("📚 Fetching finished books from Audiobookshelf...")
            all_progress = await fetch_abs_progress(abs_client)
            finished_books = filter_by_date_range(all_progress, period)

            if not finished_books:
                logger.info("✅ No finished books found in the specified period")
                return

            # Sort by finishedAt (oldest first), handle None values
            finished_books.sort(key=lambda x: x.get("finishedAt") or 0)

            # Analyze what needs syncing
            book_matcher = BookMatcher(bookwyrm_client)
            analysis = await analyze_books(
                session, abs_client, bookwyrm_client, user_id, finished_books
            )

            print_analysis(analysis, period)

            if analysis["needs_sync"] == 0:
                logger.info("✅ All finished books are already synced!")
                return

            # Confirm with user
            if not confirm_sync(force):
                return

            logger.info("")
            logger.info("🚀 Starting sync...")
            logger.info("━" * 60)
            logger.info("")

            # Temporarily override approval settings for bulk sync
            original_approval_mode = settings.book_create_approval_mode
            original_max_per_day = settings.book_create_max_per_day

            if not dry_run:
                settings.book_create_approval_mode = "none"
                settings.book_create_max_per_day = 999

            try:
                # Sync each book
                results = {"synced": 0, "skipped": 0, "failed": 0}

                for i, progress_item in enumerate(analysis["books_to_sync"], 1):
                    lib_id = progress_item["libraryItemId"]

                    # Get book title for display
                    try:
                        metadata = await abs_client.get_library_metadata(lib_id)
                        title = metadata.title
                        author = metadata.author or "Unknown"
                    except Exception:
                        title = lib_id[:8]
                        author = "Unknown"

                    logger.info(
                        f'[{i}/{analysis["needs_sync"]}] 📖 "{title}" by {author}'
                    )

                    success, status = await sync_book(
                        user_id=user_id,
                        progress_item=progress_item,
                        abs_client=abs_client,
                        bookwyrm_client=bookwyrm_client,
                        book_matcher=book_matcher,
                        session=session,
                        dry_run=dry_run,
                    )

                    if success:
                        if (
                            "already synced" in status.lower()
                            or "skipped" in status.lower()
                        ):
                            logger.info(f"   ⏭️  {status}")
                            results["skipped"] += 1
                        else:
                            logger.info(f"   ✅ {status}")
                            results["synced"] += 1
                    else:
                        logger.info(f"   ❌ {status}")
                        results["failed"] += 1

                    logger.info("")

            finally:
                # Restore original settings
                if not dry_run:
                    settings.book_create_approval_mode = original_approval_mode
                    settings.book_create_max_per_day = original_max_per_day

            # Print summary
            logger.info("━" * 60)
            if dry_run:
                logger.info("✅ Dry Run Complete!")
            else:
                logger.info("✅ Sync Complete!")
            logger.info("")
            logger.info("📊 Results:")
            logger.info(f"   ✅ Synced: {results['synced']} books")
            logger.info(f"   ⏭️  Skipped: {results['skipped']} books")
            if results["failed"] > 0:
                logger.info(f"   ❌ Failed: {results['failed']} books")
            logger.info("")

        finally:
            await bookwyrm_client.session.close()


async def main() -> None:
    """Entry point."""
    args = parse_args()

    try:
        await run_sync(
            user_id=args["user_id"],
            period=args["period"],
            dry_run=args["dry_run"],
            force=args["force"],
        )
    except KeyboardInterrupt:
        logger.info("\n\n❌ Sync cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"\n❌ Sync failed: {e}")
        logger.exception(e)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

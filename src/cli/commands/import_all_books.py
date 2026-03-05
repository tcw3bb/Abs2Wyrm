"""
Import all books command for Abs2Wyrm CLI.

Refactored from scripts/sync_finished_books.py to provide a reusable command
with period selection, backfill-progress behavior, and structured report output.
"""

import asyncio
import logging
from argparse import ArgumentParser, Namespace
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import select

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.cli.context import CLIContext, create_cli_context
from src.cli.registry import (
    add_dry_run_option,
    add_verbose_option,
    cli_command,
    create_parser,
)
from src.cli.report_models import (
    BookImportResult,
    BookImportStatus,
    ImportAllBooksReport,
    PeriodType,
)
from src.config import get_settings
from src.config.settings import Settings
from src.database.models import BookMapping, User
from src.database.session import get_db_context
from src.matching import BookMatcher
from src.sync.mapping_manager import MappingManager
from src.sync.pause_detector import PauseDetector
from src.sync.progress_syncer import ProgressSyncer

logger = logging.getLogger(__name__)


# Create parser at module level for registration
_import_parser = create_parser(
    "import-all-books",
    "Import all finished books from Audiobookshelf to BookWyrm",
    aliases=["import", "sync"],
)
add_verbose_option(_import_parser)
add_dry_run_option(_import_parser)

_import_parser.add_argument(
    "--user-id",
    type=int,
    help="Specific user ID to import for (default: first user)",
)
_import_parser.add_argument(
    "--period",
    choices=["year", "month", "all"],
    default="year",
    help="Time period for filtering finished books (default: year)",
)
_import_parser.add_argument(
    "--force",
    action="store_true",
    help="Force re-import of already mapped books",
)
_import_parser.add_argument(
    "--backfill-progress",
    action="store_true",
    help="Backfill progress for books that are already mapped",
)


def create_import_parser() -> ArgumentParser:
    """Create argument parser for import-all-books command."""
    return _import_parser


def _parse_args(args: list[str] | None = None) -> Namespace:
    """Parse command-line arguments for import-all-books."""
    return _import_parser.parse_args(args)


def filter_by_period(
    media_progress: list[dict[str, Any]], period: str
) -> list[dict[str, Any]]:
    """Filter books by date range based on finishedAt timestamp."""
    finished_books = [item for item in media_progress if item.get("isFinished", False)]

    if period == "all":
        return finished_books

    if period == "month":
        cutoff_date = datetime.now(UTC) - timedelta(days=30)
    else:
        cutoff_date = datetime.now(UTC) - timedelta(days=365)

    cutoff_ms = int(cutoff_date.timestamp() * 1000)

    result: list[dict[str, Any]] = []
    for item in finished_books:
        finished_at = item.get("finishedAt")
        if finished_at is not None and finished_at >= cutoff_ms:
            result.append(item)
    return result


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
    return await abs_client.get_current_user_media_progress()


async def analyze_books(
    session: Any,
    user_id: int,
    finished_books: list[dict[str, Any]],
    force: bool,
    backfill_progress: bool,
) -> dict[str, Any]:
    """Analyze which books need syncing."""
    book_ids = [item["libraryItemId"] for item in finished_books]
    existing_mappings = await get_existing_mappings(session, user_id, book_ids)

    needs_sync = []
    already_mapped = []

    for item in finished_books:
        lib_id = item["libraryItemId"]
        if lib_id in existing_mappings:
            if force or backfill_progress:
                needs_sync.append(item)
            else:
                already_mapped.append(item)
        else:
            needs_sync.append(item)

    return {
        "total": len(finished_books),
        "already_mapped": len(already_mapped),
        "needs_sync": len(needs_sync),
        "books_to_sync": needs_sync,
    }


async def sync_single_book(
    user_id: int,
    progress_item: dict[str, Any],
    abs_client: AudiobookshelfClient,
    bookwyrm_client: BookWyrmClient,
    book_matcher: BookMatcher,
    session: Any,
    dry_run: bool,
    settings: Settings,
) -> BookImportResult:
    """Sync a single book to BookWyrm."""
    library_item_id = progress_item["libraryItemId"]

    try:
        metadata = await abs_client.get_library_metadata(library_item_id)
        abs_book = metadata.model_dump()
    except Exception as e:
        return BookImportResult(
            library_item_id=library_item_id,
            title=library_item_id[:8],
            author="Unknown",
            status=BookImportStatus.FAILED,
            message=f"Failed to fetch metadata: {e}",
            finished_at=progress_item.get("finishedAt"),
        )

    if dry_run:
        return BookImportResult(
            library_item_id=library_item_id,
            title=abs_book.get("title", "Unknown"),
            author=abs_book.get("author", "Unknown"),
            status=BookImportStatus.DRY_RUN,
            message="Would sync (dry-run)",
            finished_at=progress_item.get("finishedAt"),
        )

    original_approval_mode = settings.book_create_approval_mode
    original_max_per_day = settings.book_create_max_per_day

    try:
        settings.book_create_approval_mode = "none"
        settings.book_create_max_per_day = 999

        mapping_manager = MappingManager(
            bookwyrm_client, book_matcher, session, audiobookshelf_client=abs_client
        )
        pause_detector = PauseDetector(
            inactivity_threshold=0,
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

        mapping = await mapping_manager.get_or_create_mapping(
            user_id=user_id,
            abs_book=abs_book,
            start_date=None,
        )

        if not mapping:
            return BookImportResult(
                library_item_id=library_item_id,
                title=abs_book.get("title", "Unknown"),
                author=abs_book.get("author", "Unknown"),
                status=BookImportStatus.FAILED,
                message="No mapping created (book creation disabled or failed)",
                finished_at=progress_item.get("finishedAt"),
            )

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
            return BookImportResult(
                library_item_id=library_item_id,
                title=abs_book.get("title", "Unknown"),
                author=abs_book.get("author", "Unknown"),
                status=BookImportStatus.SYNCED,
                message="Synced successfully",
                bookwyrm_book_id=None,
                finished_at=progress_item.get("finishedAt"),
            )
        return BookImportResult(
            library_item_id=library_item_id,
            title=abs_book.get("title", "Unknown"),
            author=abs_book.get("author", "Unknown"),
            status=BookImportStatus.SKIPPED,
            message="Skipped (already synced)",
            bookwyrm_book_id=None,
            finished_at=progress_item.get("finishedAt"),
        )

    except Exception as e:
        return BookImportResult(
            library_item_id=library_item_id,
            title=abs_book.get("title", "Unknown"),
            author=abs_book.get("author", "Unknown"),
            status=BookImportStatus.FAILED,
            message=f"Failed: {e}",
            finished_at=progress_item.get("finishedAt"),
        )
    finally:
        settings.book_create_approval_mode = original_approval_mode
        settings.book_create_max_per_day = original_max_per_day


async def resolve_import_user(session: Any, user_id: int | None) -> tuple[User, int]:
    """Resolve the import target user from CLI user_id."""
    if user_id is None:
        stmt = select(User).limit(1)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        if not user:
            raise RuntimeError("No users found in database")
        return user, cast(int, user.id)

    user = await session.get(User, user_id)
    if not user:
        raise RuntimeError(f"User {user_id} not found")
    return user, user_id


async def load_finished_books(
    abs_client: AudiobookshelfClient,
    period: str,
) -> list[dict[str, Any]]:
    """Load and sort finished books for the selected period."""
    all_progress = await fetch_abs_progress(abs_client)
    finished_books = filter_by_period(all_progress, period)
    finished_books.sort(key=lambda item: item.get("finishedAt") or 0)
    return finished_books


def update_report_analysis(
    report: ImportAllBooksReport, analysis: dict[str, Any]
) -> None:
    """Copy analysis counts onto report."""
    report.total_found = analysis["total"]
    report.already_mapped = analysis["already_mapped"]
    report.needs_sync = analysis["needs_sync"]


async def process_books_to_sync(
    books_to_sync: list[dict[str, Any]],
    context: CLIContext,
    user_id: int,
    abs_client: AudiobookshelfClient,
    bookwyrm_client: BookWyrmClient,
    book_matcher: BookMatcher,
    session: Any,
    settings: Settings,
    report: ImportAllBooksReport,
) -> None:
    """Process and sync all books in the import list."""
    total_books = len(books_to_sync)
    for index, progress_item in enumerate(books_to_sync, 1):
        lib_id = progress_item["libraryItemId"]

        try:
            metadata = await abs_client.get_library_metadata(lib_id)
            title = metadata.title
        except Exception:
            title = lib_id[:8]

        if context.verbose:
            logger.info(f"[{index}/{total_books}] Processing: {title}")

        result = await sync_single_book(
            user_id=user_id,
            progress_item=progress_item,
            abs_client=abs_client,
            bookwyrm_client=bookwyrm_client,
            book_matcher=book_matcher,
            session=session,
            dry_run=context.dry_run,
            settings=settings,
        )
        report.add_book(result)


def log_import_report(report: ImportAllBooksReport, dry_run: bool) -> None:
    """Log import command report in backward-compatible format."""
    if dry_run:
        logger.info("[DRY RUN MODE - No changes were made]")

    logger.info("")
    logger.info(f"Period: {report.period.value}")
    logger.info(f"Total Found: {report.total_found}")
    logger.info(f"Already Mapped: {report.already_mapped}")
    logger.info(f"Needs Sync: {report.needs_sync}")
    logger.info("")
    logger.info("Results:")
    logger.info(f"  Synced: {report.synced_count}")
    logger.info(f"  Skipped: {report.skipped_count}")
    logger.info(f"  Failed: {report.failed_count}")

    if report.errors:
        logger.info("")
        logger.info("Errors:")
        for err in report.errors:
            logger.info(f"  - {err}")


async def run_import(
    context: CLIContext,
    user_id: int | None,
    period: str,
    force: bool,
    backfill_progress: bool,
) -> ImportAllBooksReport:
    """Run the import-all-books command."""
    settings = context.settings

    if not settings.enable_book_create:
        raise RuntimeError(
            "Book creation is disabled (ENABLE_BOOK_CREATE=false). "
            "Enable it in your .env file to use this command."
        )

    report = ImportAllBooksReport(
        period=PeriodType(period),
        started_at=datetime.now(UTC),
        dry_run=context.dry_run,
    )

    async with get_db_context() as session:
        user, resolved_user_id = await resolve_import_user(session, user_id)

        if context.verbose:
            logger.info(f"User: {user.username} (ID: {resolved_user_id})")

        abs_client = AudiobookshelfClient.from_user(user, settings.abs_url)
        bookwyrm_client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)
        await bookwyrm_client.session.initialize()

        try:
            finished_books = await load_finished_books(abs_client, period)

            if not finished_books:
                report.completed_at = datetime.now(UTC)
                return report

            analysis = await analyze_books(
                session, resolved_user_id, finished_books, force, backfill_progress
            )
            update_report_analysis(report, analysis)

            if analysis["needs_sync"] == 0:
                report.completed_at = datetime.now(UTC)
                return report

            book_matcher = BookMatcher(bookwyrm_client)
            await process_books_to_sync(
                books_to_sync=analysis["books_to_sync"],
                context=context,
                user_id=resolved_user_id,
                abs_client=abs_client,
                bookwyrm_client=bookwyrm_client,
                book_matcher=book_matcher,
                session=session,
                settings=settings,
                report=report,
            )

        finally:
            await abs_client.disconnect()
            await bookwyrm_client.session.close()

    report.completed_at = datetime.now(UTC)
    return report


@cli_command(
    "import-all-books",
    "Import all finished books from Audiobookshelf to BookWyrm",
    aliases=["import", "sync"],
)
def import_all_books_cmd(args: Namespace) -> int:
    """Import all finished books from Audiobookshelf to BookWyrm."""
    verbose = getattr(args, "verbose", False)
    dry_run = getattr(args, "dry_run", False)

    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    settings = get_settings()

    async def run() -> int:
        async with create_cli_context(
            settings=settings,
            verbose=verbose,
            dry_run=dry_run,
        ) as context:
            try:
                report = await run_import(
                    context=context,
                    user_id=getattr(args, "user_id", None),
                    period=getattr(args, "period", "year"),
                    force=getattr(args, "force", False),
                    backfill_progress=getattr(args, "backfill_progress", False),
                )

                log_import_report(report, dry_run)

                return 0 if report.failed_count == 0 else 1

            except RuntimeError as e:
                logger.error(f"Error: {e}")
                return 1
            except Exception as e:
                logger.exception(f"Unexpected error: {e}")
                return 1

    return asyncio.run(run())

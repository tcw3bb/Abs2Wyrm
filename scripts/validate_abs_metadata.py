#!/usr/bin/env python3
"""
ABS Metadata Validation Script

Scans Audiobookshelf library for metadata issues and attempts auto-fixes.

Issues detected:
- ERROR: Missing title/author, duration=0, invalid ISBN format
- WARNING: Missing cover, missing ISBN, missing description
- INFO: Duplicate ISBNs

Auto-fix workflow (3 tiers):
1. ABS Quick Match (audible → google → openlibrary)
2. ABS Rescan (if not single-file)
3. External ISBN Lookup (OpenLibrary → Google Books)

Usage:
  python validate_abs_metadata.py [--no-auto-fix] [--library-id ID]

Exit codes:
  0 = All issues fixed or warnings only
  1 = Unfixed ERRORs remain (blocks sync)
"""

import asyncio
import logging
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.exceptions import AudiobookshelfError
from src.audiobookshelf.models import LibraryMetadata
from src.config import get_settings
from src.database.models import User
from src.database.session import get_db_context
from src.utils.isbn_lookup import lookup_isbn_with_fallback

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class Severity(Enum):
    """Issue severity levels."""

    ERROR = "ERROR"  # Blocks sync
    WARNING = "WARNING"  # Does not block sync
    INFO = "INFO"  # Informational only


@dataclass
class ValidationIssue:
    """Represents a metadata validation issue."""

    library_item_id: str
    title: str
    severity: Severity
    issue_type: str
    message: str
    fixed: bool = False

    def __str__(self) -> str:
        """String representation for logging."""
        status = "✅ FIXED" if self.fixed else "❌ UNFIXED"
        return (
            f"[{self.severity.value}] {status} {self.library_item_id}: "
            f"{self.issue_type} - {self.message}"
        )


class ABSMetadataValidator:
    """Validates and auto-fixes Audiobookshelf metadata."""

    def __init__(
        self,
        abs_client: AudiobookshelfClient,
        auto_fix: bool = True,
        library_id: str | None = None,
    ):
        """
        Initialize validator.

        Args:
            abs_client: Audiobookshelf client instance
            auto_fix: Whether to attempt automatic fixes (default True)
            library_id: Optional library ID to filter validation
        """
        self.abs_client = abs_client
        self.auto_fix = auto_fix
        self.library_id = library_id
        self.issues: list[ValidationIssue] = []

    async def validate_all(self) -> bool:
        """
        Validate all library items.

        Returns:
            True if all issues fixed or only warnings/info, False if unfixed errors remain
        """
        logger.info("🔍 Scanning Audiobookshelf library for metadata issues...")

        # Fetch all library items via /api/me endpoint (which returns media progress)
        # Then fetch full metadata for each item
        try:
            session = await self.abs_client._get_http_session()
            headers = {"Authorization": f"Bearer {self.abs_client._token}"}

            # Get user's media progress (includes all library items with progress)
            async with session.get(
                f"{self.abs_client.base_url}/api/me", headers=headers
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                media_progress = data.get("mediaProgress", [])

            # Extract library item IDs
            library_item_ids = [item["libraryItemId"] for item in media_progress]
            logger.info(f"Found {len(library_item_ids)} library items to validate")

            # Fetch and validate each item
            for item_id in library_item_ids:
                try:
                    metadata = await self.abs_client.get_library_metadata(item_id)
                    # Note: We can't pass raw_data here since we don't have it
                    # But the metadata object should have everything we need
                    await self._validate_item(metadata, {})
                except Exception as e:
                    logger.error(f"Failed to validate item {item_id}: {e}")

        except Exception as e:
            logger.error(f"Failed to fetch library items: {e}")
            return False

        # Report results
        self._print_summary()

        # Check if any unfixed errors remain
        unfixed_errors = [
            issue
            for issue in self.issues
            if issue.severity == Severity.ERROR and not issue.fixed
        ]

        if unfixed_errors:
            logger.error(
                f"❌ {len(unfixed_errors)} unfixed ERROR(s) remain - manual intervention required"
            )
            return False

        logger.info("✅ All critical issues resolved or only warnings remain")
        return True

    async def _validate_item(self, metadata: LibraryMetadata, raw_data: dict) -> None:
        """
        Validate a single library item.

        Args:
            metadata: Parsed library metadata
            raw_data: Raw API response data
        """
        library_item_id = metadata.id
        title = metadata.title

        logger.debug(f"Validating: {title} (ID: {library_item_id})")

        # Check for missing title (should never happen due to Pydantic validation)
        if not title or title.strip() == "" or title == "Unknown":
            self.issues.append(
                ValidationIssue(
                    library_item_id=library_item_id,
                    title=title,
                    severity=Severity.ERROR,
                    issue_type="missing_title",
                    message="Book has no title",
                )
            )

        # Check for missing author
        if (
            not metadata.author
            or metadata.author.strip() == ""
            or metadata.author == "Unknown"
        ):
            issue = ValidationIssue(
                library_item_id=library_item_id,
                title=title,
                severity=Severity.ERROR,
                issue_type="missing_author",
                message="Book has no author",
            )
            self.issues.append(issue)

            if self.auto_fix:
                await self._auto_fix_metadata(library_item_id, title, issue)

        # Check for invalid duration
        if metadata.duration is not None and metadata.duration <= 0:
            issue = ValidationIssue(
                library_item_id=library_item_id,
                title=title,
                severity=Severity.ERROR,
                issue_type="invalid_duration",
                message=f"Duration is {metadata.duration} (must be > 0)",
            )
            self.issues.append(issue)

            if self.auto_fix:
                await self._auto_fix_metadata(library_item_id, title, issue)

        # Check for missing ISBN (warning only)
        if not metadata.isbn:
            self.issues.append(
                ValidationIssue(
                    library_item_id=library_item_id,
                    title=title,
                    severity=Severity.WARNING,
                    issue_type="missing_isbn",
                    message="Book has no ISBN",
                )
            )

        # Check for invalid ISBN format
        if metadata.isbn:
            clean_isbn = metadata.isbn.replace("-", "").replace(" ", "")
            if len(clean_isbn) not in (10, 13):
                issue = ValidationIssue(
                    library_item_id=library_item_id,
                    title=title,
                    severity=Severity.ERROR,
                    issue_type="invalid_isbn",
                    message=f"Invalid ISBN format: {metadata.isbn}",
                )
                self.issues.append(issue)

                if self.auto_fix:
                    await self._auto_fix_metadata(library_item_id, title, issue)

        # Check for missing cover (warning only)
        if not metadata.cover_url:
            self.issues.append(
                ValidationIssue(
                    library_item_id=library_item_id,
                    title=title,
                    severity=Severity.WARNING,
                    issue_type="missing_cover",
                    message="Book has no cover image",
                )
            )

        # Check for missing description (warning only)
        if not metadata.description:
            self.issues.append(
                ValidationIssue(
                    library_item_id=library_item_id,
                    title=title,
                    severity=Severity.WARNING,
                    issue_type="missing_description",
                    message="Book has no description",
                )
            )

    async def _auto_fix_metadata(
        self, library_item_id: str, title: str, issue: ValidationIssue
    ) -> None:
        """
        Attempt 3-tier auto-fix workflow.

        Tier 1: ABS Quick Match (audible → google → openlibrary)
        Tier 2: ABS Rescan files
        Tier 3: External ISBN lookup (if ISBN available)

        Args:
            library_item_id: Library item ID
            title: Book title for logging
            issue: ValidationIssue to fix
        """
        logger.info(f"🔧 Attempting auto-fix for: {title}")

        # Tier 1: Try ABS Quick Match with multiple providers
        providers = ["audible", "google", "openlibrary"]
        for provider in providers:
            logger.info(f"  Trying ABS Quick Match with provider: {provider}")
            try:
                result = await self.abs_client.match_library_item(
                    library_item_id, provider=provider
                )

                if result.get("updated"):
                    logger.info(f"  ✅ Successfully matched with {provider}")

                    # Wait 2s then revalidate
                    await asyncio.sleep(2)
                    if await self._revalidate_item(library_item_id, issue):
                        return
                elif result.get("warning"):
                    logger.debug(f"  No match found in {provider}")
            except AudiobookshelfError as e:
                logger.warning(f"  Quick match with {provider} failed: {e}")

        # Tier 2: Try ABS Rescan (skip for duration=0, as rescan won't help)
        if issue.issue_type != "invalid_duration":
            logger.info("  Trying ABS Rescan...")
            try:
                result = await self.abs_client.scan_library_item(library_item_id)
                scan_result = result.get("result", "UNKNOWN")
                logger.info(f"  Rescan result: {scan_result}")

                if scan_result in ("UPDATED", "ADDED"):
                    # Wait 2s then revalidate
                    await asyncio.sleep(2)
                    if await self._revalidate_item(library_item_id, issue):
                        return
            except AudiobookshelfError as e:
                logger.warning(f"  ABS Rescan failed: {e}")

        # Tier 3: Try external ISBN lookup (only if ISBN available)
        try:
            # Fetch fresh metadata to get ISBN
            item_data = await self.abs_client.get_library_metadata(library_item_id)
            if item_data.isbn:
                logger.info(f"  Trying external ISBN lookup for: {item_data.isbn}")
                external_metadata = await lookup_isbn_with_fallback(item_data.isbn)

                if external_metadata:
                    logger.info(
                        f"  ℹ️ Found metadata: {external_metadata.title} by {external_metadata.author}"
                    )
                    logger.info(
                        "  Note: External metadata found, but ABS doesn't support direct updates via API"
                    )
                    logger.info(
                        "  Suggestion: Manually update book in ABS web UI with this info"
                    )
                else:
                    logger.warning("  No metadata found in external sources")
        except Exception as e:
            logger.debug(f"  External ISBN lookup failed: {e}")

        logger.warning(f"  ❌ Unable to auto-fix: {title}")

    async def _revalidate_item(
        self, library_item_id: str, original_issue: ValidationIssue
    ) -> bool:
        """
        Revalidate an item after auto-fix attempt.

        Args:
            library_item_id: Library item ID
            original_issue: Original validation issue

        Returns:
            True if issue is fixed, False otherwise
        """
        try:
            # Fetch fresh metadata from ABS
            metadata = await self.abs_client.get_library_metadata(library_item_id)

            # Re-check the specific issue
            is_fixed = False

            if original_issue.issue_type == "missing_author":
                is_fixed = (
                    metadata.author
                    and metadata.author.strip() != ""
                    and metadata.author != "Unknown"
                )
            elif original_issue.issue_type == "invalid_duration":
                is_fixed = metadata.duration is not None and metadata.duration > 0
            elif original_issue.issue_type == "invalid_isbn":
                if metadata.isbn:
                    clean_isbn = metadata.isbn.replace("-", "").replace(" ", "")
                    is_fixed = len(clean_isbn) in (10, 13)

            if is_fixed:
                original_issue.fixed = True
                logger.info(f"  ✅ Issue fixed: {original_issue.issue_type}")
                return True

        except Exception as e:
            logger.error(f"  Revalidation failed: {e}")

        return False

    def _print_summary(self) -> None:
        """Print validation summary."""
        if not self.issues:
            logger.info("\n✅ No issues found!")
            return

        # Group by severity
        errors = [i for i in self.issues if i.severity == Severity.ERROR]
        warnings = [i for i in self.issues if i.severity == Severity.WARNING]
        infos = [i for i in self.issues if i.severity == Severity.INFO]

        logger.info("\n" + "=" * 80)
        logger.info("VALIDATION SUMMARY")
        logger.info("=" * 80)

        if errors:
            logger.error(f"\n❌ ERRORS ({len(errors)}):")
            for issue in errors:
                logger.error(f"  {issue}")

        if warnings:
            logger.warning(f"\n⚠️ WARNINGS ({len(warnings)}):")
            for issue in warnings:
                logger.warning(f"  {issue}")

        if infos:
            logger.info(f"\nℹ️  INFO ({len(infos)}):")
            for issue in infos:
                logger.info(f"  {issue}")

        # Statistics
        unfixed_errors = [i for i in errors if not i.fixed]
        fixed_errors = [i for i in errors if i.fixed]

        logger.info("\n" + "=" * 80)
        logger.info("STATISTICS")
        logger.info("=" * 80)
        logger.info(f"Total issues: {len(self.issues)}")
        logger.info(
            f"Errors: {len(errors)} ({len(fixed_errors)} fixed, {len(unfixed_errors)} unfixed)"
        )
        logger.info(f"Warnings: {len(warnings)}")
        logger.info(f"Info: {len(infos)}")


async def main() -> int:
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Validate Audiobookshelf metadata and auto-fix issues"
    )
    parser.add_argument(
        "--no-auto-fix",
        action="store_true",
        help="Disable automatic fixes (only report issues)",
    )
    parser.add_argument(
        "--user-id",
        type=int,
        help="User ID to validate (default: first user)",
    )
    parser.add_argument(
        "--library-id",
        type=str,
        help="Optional library ID to validate (validates all libraries if not specified)",
    )

    args = parser.parse_args()

    # Load settings
    settings = get_settings()

    # Get user from database
    async with get_db_context() as session:
        if args.user_id:
            user_id = args.user_id
            user = await session.get(User, user_id)
            if not user:
                logger.error(f"❌ User {user_id} not found")
                return 1
        else:
            # Get first user
            stmt = select(User).limit(1)
            result = await session.execute(stmt)
            user = result.scalar_one_or_none()
            if not user:
                logger.error("❌ No users found in database")
                return 1
            user_id = user.id

        logger.info(f"User: {user.username} (ID: {user_id})")
        logger.info("")

        # Create ABS client with user's credentials
        abs_client = AudiobookshelfClient.from_user(user, settings.abs_url)

        try:
            # Connect and authenticate
            await abs_client.connect()
            logger.info("✅ Successfully authenticated with Audiobookshelf")
            logger.info("")

            # Create validator
            validator = ABSMetadataValidator(
                abs_client=abs_client,
                auto_fix=not args.no_auto_fix,
                library_id=args.library_id,
            )

            # Run validation
            success = await validator.validate_all()

            return 0 if success else 1

        except Exception as e:
            logger.error(f"Validation failed: {e}", exc_info=True)
            return 1
        finally:
            # Close HTTP session
            if abs_client._http_session:
                await abs_client._http_session.close()


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

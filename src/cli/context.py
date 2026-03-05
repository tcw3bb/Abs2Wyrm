"""
Shared runtime context for CLI commands.

Provides access to settings and database session for CLI operations.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from src.config.settings import Settings
from src.database.session import get_db_context

logger = logging.getLogger(__name__)


@dataclass
class CLIContext:
    """
    Runtime context for CLI commands.

    Provides shared access to settings, database, and CLI options.
    """

    settings: Settings
    verbose: bool = False
    dry_run: bool = False
    output_path: str | None = None

    db_session: AsyncSession | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Configure logging based on verbose flag."""
        if self.verbose:
            logging.getLogger().setLevel(logging.DEBUG)
            logger.debug("Verbose logging enabled")

    async def get_db(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Get database session for the context.

        Yields:
            AsyncSession: Database session.

        Example:
            async with context.get_db() as session:
                # Use session
        """
        async with get_db_context() as session:
            yield session

    def is_dry_run(self) -> bool:
        """Check if running in dry-run mode."""
        return self.dry_run

    def get_output_path(self) -> str | None:
        """Get configured output path."""
        return self.output_path


@asynccontextmanager
async def create_cli_context(
    settings: Settings,
    verbose: bool = False,
    dry_run: bool = False,
    output_path: str | None = None,
) -> AsyncGenerator[CLIContext, None]:
    """
    Create CLI context with database session.

    Args:
        settings: Application settings.
        verbose: Enable verbose logging.
        dry_run: Run in dry-run mode.
        output_path: Output path for commands.

    Yields:
        CLIContext: Configured context.

    Example:
        settings = Settings()
        async with create_cli_context(settings, verbose=True) as ctx:
            async with ctx.get_db() as session:
                # Use session
    """
    context = CLIContext(
        settings=settings,
        verbose=verbose,
        dry_run=dry_run,
        output_path=output_path,
    )
    logger.debug(f"Created CLI context (verbose={verbose}, dry_run={dry_run})")
    yield context
    logger.debug("CLI context closed")


class ContextError(Exception):
    """Raised when CLI context operations fail."""


class SettingsNotLoadedError(ContextError):
    """Raised when settings are not loaded."""

    def __init__(self) -> None:
        super().__init__("Settings not loaded. Initialize CLI first.")


class DatabaseNotAvailableError(ContextError):
    """Raised when database is not available."""

    def __init__(self) -> None:
        super().__init__("Database session not available")

"""
Background worker for connecting to Audiobookshelf WebSocket and syncing progress.

Manages WebSocket connections for all active users and routes progress events
to the sync system.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.models import ProgressUpdate
from src.audiobookshelf.progress_poller import ProgressPoller
from src.bookwyrm.client import BookWyrmClient
from src.config import get_settings
from src.database.models import User
from src.matching import BookMatcher
from src.sync.pause_detector import PauseDetector

logger = logging.getLogger(__name__)


class SyncWorker:
    """
    Background worker for managing Audiobookshelf WebSocket connections.

    Connects to Audiobookshelf for each active user, listens for progress
    updates, and routes them to the sync system.
    """

    def __init__(self, db_session_factory: Callable):
        """
        Initialize sync worker.

        Args:
            db_session_factory: Factory function to create database sessions.
        """
        self.db_session_factory = db_session_factory
        self.running = False
        self.connections: dict[int, AudiobookshelfClient] = {}  # user_id -> client
        self.pollers: dict[int, ProgressPoller] = {}  # user_id -> poller
        self.pause_detectors: dict[int, PauseDetector] = (
            {}
        )  # user_id -> cached PauseDetector
        self._tasks: list[asyncio.Task] = []
        self.settings = get_settings()

        logger.info("SyncWorker initialized")

    async def start(self) -> None:
        """
        Start worker and connect to all users' ABS instances.

        Queries all active users from database and establishes WebSocket
        connections for each user.
        """
        if self.running:
            logger.warning("Worker already running")
            return

        logger.info("Starting sync worker")
        self.running = True

        # Query all active users
        async with self.db_session_factory() as session:
            stmt = select(User).where(User.is_active.is_(True))
            result = await session.execute(stmt)
            users = result.scalars().all()

            if not users:
                logger.warning("No active users found")
                return

            logger.info(f"Found {len(users)} active users")

            # Connect to each user's ABS instance
            for user in users:
                try:
                    await self._connect_user(user)
                except Exception as e:
                    logger.error(
                        f"Failed to connect user {user.id} ({user.username}): {e}",
                        exc_info=True,
                    )

        logger.info(f"Worker started with {len(self.connections)} active connections")

    async def stop(self) -> None:
        """
        Gracefully shutdown all connections.

        Disconnects all WebSocket clients and cancels all background tasks.
        """
        if not self.running:
            logger.warning("Worker not running")
            return

        logger.info("Stopping sync worker")
        self.running = False

        # Cancel all background tasks
        for task in self._tasks:
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

        self._tasks.clear()

        # Stop all progress pollers
        for user_id, poller in list(self.pollers.items()):
            try:
                logger.info(f"Stopping progress poller for user {user_id}")
                await poller.stop()
            except Exception as e:
                logger.error(f"Error stopping poller for user {user_id}: {e}")

        self.pollers.clear()

        # Disconnect all clients
        for user_id, client in list(self.connections.items()):
            try:
                logger.info(f"Disconnecting user {user_id}")
                await client.disconnect()
            except Exception as e:
                logger.error(f"Error disconnecting user {user_id}: {e}")

        self.connections.clear()
        logger.info("Worker stopped")

    async def _connect_user(self, user: User) -> None:
        """
        Connect to Audiobookshelf for a specific user.

        Args:
            user: User model instance.
        """
        try:
            user_id = cast(int, user.id)

            # Create AudiobookshelfClient using class method
            client = AudiobookshelfClient.from_user(
                user=user,
                abs_url=self.settings.abs_url,
                max_reconnect_attempts=(
                    self.settings.ws_max_reconnect_attempts
                    if self.settings.ws_max_reconnect_attempts > 0
                    else 999
                ),
            )

            # Register progress callback for WebSocket events (if they exist)
            client.on_progress_update(
                lambda progress_update: asyncio.create_task(  # type: ignore[arg-type]
                    self._handle_progress_event(user_id, progress_update, client)
                )
            )

            # Connect to WebSocket
            await client.connect()

            # Store connection
            self.connections[user_id] = client

            # Create ProgressPoller for REST API polling
            # This is the primary mechanism for detecting progress changes
            poller = ProgressPoller(
                abs_client=client,
                poll_interval=self.settings.progress_poll_interval_seconds,
                min_progress_change=float(user.min_progress_change) / 100.0,
            )

            # Register progress callback for polling
            poller.on_progress_update(
                lambda progress_update: asyncio.create_task(  # type: ignore[arg-type]
                    self._handle_progress_event(user_id, progress_update, client)
                )
            )

            # Start polling
            await poller.start()

            # Store poller
            self.pollers[user_id] = poller

            logger.info(
                f"Connected to Audiobookshelf for user {user.id} ({user.username})"
            )
            logger.info(
                f"Started progress polling for user {user.id} "
                f"(interval: {self.settings.progress_poll_interval_seconds}s)"
            )

        except Exception as e:
            logger.error(
                f"Failed to connect user {user.id} ({user.username}): {e}",
                exc_info=True,
            )
            raise

    async def _fetch_book_metadata(
        self, abs_client: AudiobookshelfClient, library_item_id: str
    ) -> dict[str, Any]:
        """
        Fetch book metadata from Audiobookshelf.

        Args:
            abs_client: Audiobookshelf client instance.
            library_item_id: Library item ID to fetch.

        Returns:
            Dictionary with book metadata (id, title, author, isbn, asin).
        """
        try:
            metadata = await abs_client.get_library_metadata(library_item_id)

            # Construct abs_book dict with metadata
            return {
                "id": metadata.id,
                "title": metadata.title,
                "author": metadata.author,
                "isbn": metadata.isbn,
                "asin": metadata.asin,
                "cover_url": getattr(metadata, "cover_url", None),
            }

        except Exception as e:
            logger.warning(f"Failed to fetch metadata for {library_item_id}: {e}")
            # Use minimal book info
            return {
                "id": library_item_id,
                "title": "Unknown",
                "author": "Unknown",
            }

    async def _create_sync_components(
        self, user: User, abs_client: AudiobookshelfClient
    ) -> dict[str, Any]:
        """
        Create BookWyrm client, BookMatcher, PauseDetector, and pass ABS client for a user.
        Reuses cached PauseDetector to maintain session state across syncs.

        Args:
            user: User model instance.
            abs_client: Audiobookshelf client instance.

        Returns:
            Dictionary with bookwyrm_client, book_matcher, pause_detector, and abs_client.
        """
        # Create BookWyrm client for this user using class method
        bookwyrm_client = BookWyrmClient.from_user(
            user=user,
            bookwyrm_domain=self.settings.bookwyrm_domain,
        )

        # Create BookMatcher
        book_matcher = BookMatcher(
            bookwyrm_client=bookwyrm_client,
        )

        # Use cached PauseDetector for this user (or create if not exists)
        # This maintains session state so the pause detector can track
        # when books were last synced, allowing proper min_interval enforcement
        user_id = cast(int, user.id)
        if user_id not in self.pause_detectors:
            self.pause_detectors[user_id] = PauseDetector(
                inactivity_threshold=int(user.pause_detection_minutes) * 60,
                progress_delta_threshold=float(user.min_progress_change) / 100.0,
                min_sync_interval=self.settings.min_sync_interval_seconds,
            )
        pause_detector = self.pause_detectors[user_id]

        return {
            "bookwyrm_client": bookwyrm_client,
            "book_matcher": book_matcher,
            "pause_detector": pause_detector,
            "abs_client": abs_client,
        }

    async def _execute_sync(
        self,
        user_id: int,
        abs_book: dict[str, Any],
        progress_update: ProgressUpdate,
        components: dict[str, Any],
        session: AsyncSession,
    ) -> bool:
        """
        Execute the actual progress sync operation.

        Args:
            user_id: User ID.
            abs_book: Book metadata dictionary.
            progress_update: Progress update from ABS.
            components: Dict with bookwyrm_client, book_matcher, pause_detector.
            session: Database session.

        Returns:
            True if sync was successful, False otherwise.
        """
        from src.sync.progress_syncer import ProgressSyncer

        syncer = ProgressSyncer(
            bookwyrm_client=components["bookwyrm_client"],
            book_matcher=components["book_matcher"],
            pause_detector=components["pause_detector"],
            db_session=session,
            audiobookshelf_client=components["abs_client"],
            auto_add_threshold=0.90,
            dry_run=self.settings.dry_run,
        )

        success = await syncer.sync_progress(
            user_id=user_id,
            abs_book=abs_book,
            current_time=progress_update.current_time,
            duration=progress_update.duration,
            is_finished=progress_update.is_finished,
            started_at=progress_update.started_at,
            finished_at=progress_update.finished_at,
        )

        if success:
            logger.info(
                f"Successfully synced progress for user {user_id}, "
                f"book {progress_update.library_item_id}"
            )
        else:
            logger.debug(
                f"Sync not performed for user {user_id}, "
                f"book {progress_update.library_item_id}"
            )

        return success

    async def _handle_progress_event(
        self,
        user_id: int,
        progress_update: ProgressUpdate,
        abs_client: AudiobookshelfClient,
    ) -> None:
        """
        Handle progress update event from Audiobookshelf.

        Args:
            user_id: User ID.
            progress_update: Validated progress update from ABS.
            abs_client: Audiobookshelf client instance.
        """
        components = None
        try:
            logger.debug(
                f"Received progress event for user {user_id}: {progress_update}"
            )

            # Create new database session for this operation
            async with self.db_session_factory() as session:
                # Get user from database
                user = await session.get(User, user_id)
                if not user:
                    logger.error(f"User {user_id} not found in database")
                    return

                # Fetch book metadata
                abs_book = await self._fetch_book_metadata(
                    abs_client, progress_update.library_item_id
                )

                # Create sync components
                components = await self._create_sync_components(user, abs_client)

                # Execute sync
                await self._execute_sync(
                    user_id, abs_book, progress_update, components, session
                )

        except Exception as e:
            logger.error(
                f"Error handling progress event for user {user_id}: {e}",
                exc_info=True,
            )
        finally:
            # Close BookWyrm session to prevent resource leaks
            if components and "bookwyrm_client" in components:
                try:
                    await components["bookwyrm_client"].session.close()
                except Exception as e:
                    logger.debug(f"Error closing BookWyrm session: {e}")

    async def add_user(self, user_id: int) -> bool:
        """
        Add a new user connection to the worker.

        Args:
            user_id: User ID to add.

        Returns:
            True if user was successfully added, False otherwise.
        """
        if user_id in self.connections:
            logger.warning(f"User {user_id} already connected")
            return False

        try:
            async with self.db_session_factory() as session:
                user = await session.get(User, user_id)
                if not user:
                    logger.error(f"User {user_id} not found")
                    return False

                if not user.is_active:
                    logger.warning(f"User {user_id} is not active")
                    return False

                await self._connect_user(user)
                logger.info(f"Added user {user_id} to worker")
                return True

        except Exception as e:
            logger.error(f"Failed to add user {user_id}: {e}", exc_info=True)
            return False

    async def remove_user(self, user_id: int) -> bool:
        """
        Remove a user connection from the worker.

        Args:
            user_id: User ID to remove.

        Returns:
            True if user was successfully removed, False otherwise.
        """
        if user_id not in self.connections:
            logger.warning(f"User {user_id} not connected")
            return False

        try:
            client = self.connections[user_id]
            await client.disconnect()
            del self.connections[user_id]
            logger.info(f"Removed user {user_id} from worker")
            return True

        except Exception as e:
            logger.error(f"Failed to remove user {user_id}: {e}", exc_info=True)
            return False

    def is_user_connected(self, user_id: int) -> bool:
        """
        Check if a user is currently connected.

        Args:
            user_id: User ID to check.

        Returns:
            True if user is connected, False otherwise.
        """
        return user_id in self.connections and self.connections[user_id].is_connected

    @property
    def active_connections(self) -> int:
        """
        Get number of active connections.

        Returns:
            Number of active WebSocket connections.
        """
        return len(self.connections)

"""
Background worker for connecting to Audiobookshelf WebSocket and syncing progress.

Manages WebSocket connections for all active users and routes progress events
to the sync system.
"""

import asyncio
import logging
from typing import Any, Callable, Optional

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.models import ProgressUpdate
from src.bookwyrm.client import BookWyrmClient
from src.config import get_settings
from src.database.models import User
from src.database.session import get_db
from src.matching import BookMatcher
from src.sync.pause_detector import PauseDetector
from src.worker.event_router import EventRouter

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
            db_session_factory: Factory function for creating database sessions.
        """
        self.db_session_factory = db_session_factory
        self.connections: dict[int, AudiobookshelfClient] = {}
        self.running = False
        self.settings = get_settings()
        self._tasks: list[asyncio.Task] = []

        # Initialize encryption for password decryption
        self.fernet = Fernet(self.settings.encryption_key.encode())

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
            stmt = select(User).where(User.is_active == True)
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
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        self._tasks.clear()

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
            # Decrypt user's ABS password
            abs_password = self.fernet.decrypt(user.abs_password).decode()

            # Create AudiobookshelfClient
            client = AudiobookshelfClient(
                base_url=self.settings.abs_url,
                username=user.username,
                password=abs_password,
                max_reconnect_attempts=self.settings.ws_max_reconnect_attempts
                if self.settings.ws_max_reconnect_attempts > 0
                else 999,
            )

            # Register progress callback
            client.on_progress_update(
                lambda progress_update: asyncio.create_task(
                    self._handle_progress_event(user.id, progress_update, client)
                )
            )

            # Connect to WebSocket
            await client.connect()

            # Store connection
            self.connections[user.id] = client

            logger.info(
                f"Connected to Audiobookshelf for user {user.id} ({user.username})"
            )

        except Exception as e:
            logger.error(
                f"Failed to connect user {user.id} ({user.username}): {e}",
                exc_info=True,
            )
            raise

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

                # Get library metadata from Audiobookshelf
                try:
                    metadata = await abs_client.get_library_metadata(
                        progress_update.library_item_id
                    )

                    # Construct abs_book dict with metadata
                    abs_book = {
                        "id": metadata.id,
                        "title": metadata.title,
                        "author": metadata.author,
                        "isbn": metadata.isbn,
                        "asin": metadata.asin,
                    }

                except Exception as e:
                    logger.warning(
                        f"Failed to fetch metadata for {progress_update.library_item_id}: {e}"
                    )
                    # Use minimal book info
                    abs_book = {
                        "id": progress_update.library_item_id,
                        "title": "Unknown",
                        "author": "Unknown",
                    }

                # Create BookWyrm client for this user
                from src.bookwyrm.session import BookWyrmSession

                bookwyrm_password = self.fernet.decrypt(user.bookwyrm_password).decode()
                bookwyrm_session = BookWyrmSession(
                    base_url=self.settings.bookwyrm_base_url,
                    username=user.bookwyrm_username,
                    password=bookwyrm_password,
                )
                bookwyrm_client = BookWyrmClient(session=bookwyrm_session)

                # Create BookMatcher
                book_matcher = BookMatcher(
                    bookwyrm_client=bookwyrm_client,
                )

                # Create PauseDetector with user's settings
                pause_detector = PauseDetector(
                    inactivity_threshold=user.pause_detection_minutes * 60,  # Convert minutes to seconds
                    progress_delta_threshold=user.min_progress_change / 100.0,
                    min_sync_interval=self.settings.min_sync_interval_seconds,
                )

                # Create EventRouter
                event_router = EventRouter(
                    bookwyrm_client=bookwyrm_client,
                    book_matcher=book_matcher,
                    pause_detector=pause_detector,
                )

                # Convert ProgressUpdate to dict for routing
                raw_event = {
                    "libraryItemId": progress_update.library_item_id,
                    "progress": progress_update.progress,
                    "currentTime": progress_update.current_time,
                    "duration": progress_update.duration,
                    "isFinished": progress_update.is_finished,
                }

                # Route event to ProgressSyncer via EventRouter
                # Note: We need to pass abs_book separately since EventRouter
                # doesn't have direct access to it
                from src.sync.progress_syncer import ProgressSyncer

                syncer = ProgressSyncer(
                    bookwyrm_client=bookwyrm_client,
                    book_matcher=book_matcher,
                    pause_detector=pause_detector,
                    db_session=session,
                    auto_add_threshold=0.90,
                )

                success = await syncer.sync_progress(
                    user_id=user_id,
                    abs_book=abs_book,
                    current_time=progress_update.current_time,
                    duration=progress_update.duration,
                    is_finished=progress_update.is_finished,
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

        except Exception as e:
            logger.error(
                f"Error handling progress event for user {user_id}: {e}",
                exc_info=True,
            )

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

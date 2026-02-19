"""
Progress polling service for Audiobookshelf.

Since Audiobookshelf does not broadcast progress events via WebSocket in real-time,
this module implements a polling mechanism to detect progress changes via REST API.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.models import ProgressUpdate

logger = logging.getLogger(__name__)


class ProgressPoller:
    """
    Polls Audiobookshelf REST API for progress changes.

    This is more reliable than WebSocket events, as ABS doesn't broadcast
    progress updates in real-time via WebSocket for API key authentication.
    """

    def __init__(
        self,
        abs_client: AudiobookshelfClient,
        poll_interval: int = 30,  # TODO: Increase to 7200 (2 hours) for production cron-based sync
        min_progress_change: float = 0.01,  # 1% minimum change to trigger callback
    ) -> None:
        """
        Initialize progress poller.

        Args:
            abs_client: Audiobookshelf client instance
            poll_interval: Seconds between polls (default: 30 for testing, use 7200 for production)
            min_progress_change: Minimum progress change to trigger callback (0.0-1.0)

        Note:
            For production, consider setting poll_interval to 7200 (2 hours) and triggering
            via cron job instead of continuous polling to reduce server load.
        """
        self.abs_client = abs_client
        self.poll_interval = poll_interval
        self.min_progress_change = min_progress_change

        # Track last known progress for each library item
        self._last_progress: dict[str, dict[str, Any]] = {}

        # Progress update callbacks
        self._progress_callbacks: list[Callable[[ProgressUpdate], None]] = []

        # Polling task
        self._poll_task: asyncio.Task | None = None
        self._running = False

    def on_progress_update(self, callback: Callable[[ProgressUpdate], None]) -> None:
        """
        Register a callback for progress update events.

        Args:
            callback: Function to call when progress changes are detected.
                      Receives ProgressUpdate model with validated data.
                      Can be sync or async function.
        """
        self._progress_callbacks.append(callback)
        logger.debug(f"Registered progress callback: {callback.__name__}")

    async def start(self) -> None:
        """Start polling for progress changes."""
        if self._running:
            logger.warning("Progress poller already running")
            return

        self._running = True
        self._poll_task = asyncio.create_task(self._poll_loop())
        logger.info(
            f"Progress poller started (interval: {self.poll_interval}s, "
            f"min change: {self.min_progress_change:.1%})"
        )

    async def stop(self) -> None:
        """Stop polling for progress changes."""
        if not self._running:
            logger.warning("Progress poller not running")
            return

        self._running = False

        if self._poll_task and not self._poll_task.done():
            self._poll_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poll_task

        logger.info("Progress poller stopped")

    async def _poll_loop(self) -> None:
        """Main polling loop."""
        logger.info(f"Poll loop started, running={self._running}")
        while self._running:
            try:
                logger.debug("Executing poll check...")
                await self._check_for_progress_changes()
            except Exception as e:
                logger.error(f"Error polling for progress changes: {e}", exc_info=True)

            # Wait before next poll
            logger.debug(f"Waiting {self.poll_interval}s until next poll")
            await asyncio.sleep(self.poll_interval)

    async def _check_for_progress_changes(self) -> None:
        """
        Poll REST API and check for progress changes.

        Compares current progress with last known progress and triggers
        callbacks for significant changes.
        """
        try:
            # Get current user progress via REST API
            # We'll need to add a method to AudiobookshelfClient to fetch this
            session = await self.abs_client._get_http_session()

            token = self.abs_client._token
            if not token:
                logger.warning("No token available for progress polling - skipping")
                return

            logger.debug(f"Polling progress from {self.abs_client.base_url}/api/me")
            headers = {"Authorization": f"Bearer {token}"}
            async with session.get(
                f"{self.abs_client.base_url}/api/me",
                headers=headers,
            ) as response:
                if response.status != 200:
                    logger.warning(
                        f"Failed to fetch user progress: HTTP {response.status}"
                    )
                    return

                data = await response.json()
                media_progress = data.get("mediaProgress", [])
                logger.debug(f"Found {len(media_progress)} items with progress")

            # Filter to only: in-progress books + last 5 finished books
            filtered_progress = self._filter_relevant_books(media_progress)
            logger.debug(
                f"Filtered to {len(filtered_progress)} relevant books "
                f"(in-progress + last 5 finished)"
            )

            # Process each progress item
            for progress_item in filtered_progress:
                library_item_id = progress_item.get("libraryItemId")
                if not library_item_id:
                    continue

                # Check if this is a new or updated progress
                await self._process_progress_item(library_item_id, progress_item)

        except Exception as e:
            logger.error(f"Error checking progress changes: {e}", exc_info=True)

    def _filter_relevant_books(
        self, media_progress: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        Filter books to only sync recent/active books.

        Strategy:
        - Include ALL in-progress books (not finished)
        - Include only the LAST 5 finished books (by finishedAt timestamp, fallback to lastUpdate)

        This prevents syncing hundreds of old finished books on startup.

        Args:
            media_progress: Full list of media progress from Audiobookshelf

        Returns:
            Filtered list of relevant books to sync
        """
        in_progress = []
        finished = []

        for item in media_progress:
            is_finished = item.get("isFinished", False)
            progress = item.get("progress", 0.0)

            # Consider a book "in progress" if:
            # - Not marked as finished, OR
            # - Progress is between 0.01% and 99.9% (to catch edge cases)
            if not is_finished or (0.0001 < progress < 0.999):
                in_progress.append(item)
            else:
                finished.append(item)

        # Sort finished books by finishedAt (most recent first), fallback to lastUpdate
        finished.sort(
            key=lambda x: x.get("finishedAt") or x.get("lastUpdate") or 0, reverse=True
        )

        # Only include 5 most recent finished books to save API calls
        recent_finished = finished[:5]

        logger.info(
            f"Book filter: {len(in_progress)} in-progress, "
            f"{len(recent_finished)} recent finished (out of {len(finished)} total finished)"
        )

        return in_progress + recent_finished

    async def _process_progress_item(
        self, library_item_id: str, progress_item: dict[str, Any]
    ) -> None:
        """
        Process a single progress item and trigger callbacks if changed.

        Args:
            library_item_id: Library item ID
            progress_item: Progress data from API
        """
        last_update = progress_item.get("lastUpdate", 0)
        current_time = progress_item.get("currentTime", 0.0)
        duration = progress_item.get("duration", 0.0)
        progress = progress_item.get("progress", 0.0)
        is_finished = progress_item.get("isFinished", False)
        started_at = progress_item.get("startedAt")  # Timestamp in milliseconds
        finished_at = progress_item.get("finishedAt")  # Timestamp in milliseconds

        # Skip books with invalid duration (0 or negative)
        # These are usually incomplete/broken audiobook files
        if duration <= 0:
            logger.debug(
                f"Skipping {library_item_id[:8]}... - invalid duration: {duration}"
            )
            return

        # Get last known progress for this item
        last_known = self._last_progress.get(library_item_id, {})
        last_known_update = last_known.get("lastUpdate", 0)
        last_known_progress = last_known.get("progress", 0.0)

        # Check if progress has changed significantly
        progress_delta = abs(progress - last_known_progress)

        has_changed = last_update > last_known_update and (  # Timestamp changed
            progress_delta >= self.min_progress_change  # Significant progress change
            or is_finished  # Book finished
            or last_known.get("isFinished", False)
            != is_finished  # Finish status changed
        )

        # DEBUG: Log every check (first 3 books only to avoid spam)
        if len(self._last_progress) <= 3 or library_item_id not in self._last_progress:
            logger.info(
                f"[DEBUG] {library_item_id[:8]}... - "
                f"Progress: {progress:.1%}, LastUpdate: {last_update}, "
                f"PrevUpdate: {last_known_update}, Delta: {progress_delta:.1%}, "
                f"Changed: {has_changed}"
            )

        if has_changed:
            logger.info(
                f"Progress changed for {library_item_id}: "
                f"{last_known_progress:.1%} -> {progress:.1%} "
                f"(delta: {progress_delta:.1%})"
            )

            # Update last known progress
            self._last_progress[library_item_id] = {
                "lastUpdate": last_update,
                "progress": progress,
                "currentTime": current_time,
                "duration": duration,
                "isFinished": is_finished,
            }

            # Create ProgressUpdate model and trigger callbacks
            try:
                progress_update = ProgressUpdate(
                    library_item_id=library_item_id,
                    progress=progress,
                    current_time=current_time,
                    duration=duration,
                    is_finished=is_finished,
                    timestamp=datetime.fromtimestamp(last_update / 1000.0),
                    started_at=started_at,
                    finished_at=finished_at,
                )

                # Call all registered callbacks
                for callback in self._progress_callbacks:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(progress_update)
                        else:
                            callback(progress_update)
                    except Exception as e:
                        logger.error(
                            f"Error in progress callback {callback.__name__}: {e}",
                            exc_info=True,
                        )

            except Exception as e:
                logger.error(
                    f"Failed to create ProgressUpdate for {library_item_id}: {e}",
                    exc_info=True,
                )
        elif library_item_id not in self._last_progress:
            # First time seeing this book - store initial state WITHOUT triggering sync
            logger.info(
                f"First poll for {library_item_id[:8]}... - "
                f"storing initial progress: {progress:.1%}"
            )
            self._last_progress[library_item_id] = {
                "lastUpdate": last_update,
                "progress": progress,
                "currentTime": current_time,
                "duration": duration,
                "isFinished": is_finished,
            }
            # Don't trigger callbacks for initial state - just store and continue
        else:
            logger.debug(
                f"No significant progress change for {library_item_id}: "
                f"{progress:.1%} (delta: {progress_delta:.1%})"
            )

"""
Pause detection for Audiobookshelf listening sessions.

Detects when to sync progress to BookWyrm using multiple strategies:
- Inactivity threshold (no updates for N seconds)
- Progress delta threshold (progress changed by N%)
- Minimum sync interval (never sync more than once per N seconds)
- Explicit finish events (audiobook completed)
"""

import logging
import warnings
from dataclasses import dataclass
from datetime import datetime

warnings.filterwarnings("ignore", category=DeprecationWarning, module="datetime")

logger = logging.getLogger(__name__)


@dataclass
class ListeningSession:
    """
    Tracks listening state for a user/book combination.

    Attributes:
        user_id: User identifier.
        book_id: Audiobookshelf library item ID.
        last_update: Timestamp of last progress update.
        last_progress: Last known progress percentage (0.0-1.0).
        last_sync: Timestamp of last sync to BookWyrm (None if never synced).
    """

    user_id: int
    book_id: str
    last_update: datetime
    last_progress: float
    last_sync: datetime | None = None


class PauseDetector:
    """
    Detects when audiobook listening has paused and should sync to BookWyrm.

    Uses multiple strategies to determine optimal sync timing:
    1. Inactivity: No progress updates for X seconds (default: 120s)
    2. Progress delta: Progress changed by X% (default: 5%)
    3. Minimum interval: Never sync more than once per X seconds (default: 60s)
    4. Explicit finish: Always sync when audiobook is finished

    Example:
        >>> detector = PauseDetector(
        ...     inactivity_threshold=120,
        ...     progress_delta_threshold=0.05,
        ...     min_sync_interval=60
        ... )
        >>> should_sync, reason = detector.should_sync(
        ...     user_id=1,
        ...     book_id="abc123",
        ...     current_progress=0.25
        ... )
        >>> if should_sync:
        ...     print(f"Sync triggered: {reason}")
    """

    def __init__(
        self,
        inactivity_threshold: int = 120,  # seconds
        progress_delta_threshold: float = 0.05,  # 5%
        min_sync_interval: int = 60,  # seconds
    ):
        """
        Initialize pause detector.

        Args:
            inactivity_threshold: Seconds of inactivity before triggering sync.
            progress_delta_threshold: Minimum progress change to trigger sync (0.0-1.0).
            min_sync_interval: Minimum seconds between syncs.
        """
        self.inactivity_threshold = inactivity_threshold
        self.progress_delta_threshold = progress_delta_threshold
        self.min_sync_interval = min_sync_interval
        self.sessions: dict[str, ListeningSession] = {}

        logger.debug(
            f"PauseDetector initialized: inactivity={inactivity_threshold}s, "
            f"progress_delta={progress_delta_threshold:.2%}, "
            f"min_interval={min_sync_interval}s"
        )

    def should_sync(
        self,
        user_id: int,
        book_id: str,
        current_progress: float,
        is_finished: bool = False,
    ) -> tuple[bool, str]:
        """
        Determine if progress should be synced to BookWyrm.

        Args:
            user_id: User identifier.
            book_id: Audiobookshelf library item ID.
            current_progress: Current progress percentage (0.0-1.0).
            is_finished: Whether audiobook is marked as finished.

        Returns:
            Tuple of (should_sync: bool, reason: str).
            Reasons:
            - "first_update": First update for this user/book
            - "finished": Audiobook marked as finished
            - "inactivity": Exceeded inactivity threshold
            - "progress_delta": Progress changed by threshold amount
            - "min_interval": Within minimum sync interval
            - "no_trigger": No sync trigger conditions met

        Examples:
            >>> detector = PauseDetector()
            >>> should_sync, reason = detector.should_sync(1, "abc", 0.25)
            >>> print(f"{should_sync}: {reason}")
            True: first_update
        """
        now = datetime.utcnow()
        session_key = self._make_session_key(user_id, book_id)

        # Always sync on finish
        if is_finished:
            logger.info(f"Sync triggered for user {user_id}, book {book_id}: finished")
            self._update_session(session_key, user_id, book_id, now, current_progress)
            return (True, "finished")

        # Get or create session
        session = self.sessions.get(session_key)

        if session is None:
            # First update for this user/book - always sync
            logger.info(
                f"Sync triggered for user {user_id}, book {book_id}: first_update"
            )
            self._update_session(session_key, user_id, book_id, now, current_progress)
            return (True, "first_update")

        # Check minimum sync interval
        if session.last_sync is not None:
            seconds_since_sync = (now - session.last_sync).total_seconds()
            if seconds_since_sync < self.min_sync_interval:
                logger.debug(
                    f"Sync blocked for user {user_id}, book {book_id}: "
                    f"min_interval ({seconds_since_sync:.1f}s < "
                    f"{self.min_sync_interval}s)"
                )
                # Update session state but don't sync
                self._update_session_no_sync(
                    session_key, user_id, book_id, now, current_progress
                )
                return (False, "min_interval")

        # Check inactivity threshold
        seconds_since_update = (now - session.last_update).total_seconds()
        if seconds_since_update >= self.inactivity_threshold:
            logger.info(
                f"Sync triggered for user {user_id}, book {book_id}: "
                f"inactivity ({seconds_since_update:.1f}s >= "
                f"{self.inactivity_threshold}s)"
            )
            self._update_session(session_key, user_id, book_id, now, current_progress)
            return (True, "inactivity")

        # Check progress delta threshold
        progress_delta = abs(current_progress - session.last_progress)
        if progress_delta >= self.progress_delta_threshold:
            logger.info(
                f"Sync triggered for user {user_id}, book {book_id}: "
                f"progress_delta ({progress_delta:.2%} >= "
                f"{self.progress_delta_threshold:.2%})"
            )
            self._update_session(session_key, user_id, book_id, now, current_progress)
            return (True, "progress_delta")

        # No sync conditions met
        logger.debug(
            f"No sync for user {user_id}, book {book_id}: "
            f"inactivity={seconds_since_update:.1f}s/{self.inactivity_threshold}s, "
            f"delta={progress_delta:.2%}/{self.progress_delta_threshold:.2%}"
        )
        # Update session state but don't sync
        self._update_session_no_sync(
            session_key, user_id, book_id, now, current_progress
        )
        return (False, "no_trigger")

    def _make_session_key(self, user_id: int, book_id: str) -> str:
        """
        Generate unique session key for user/book combination.

        Args:
            user_id: User identifier.
            book_id: Book identifier.

        Returns:
            Session key string.
        """
        return f"{user_id}:{book_id}"

    def _update_session(
        self,
        session_key: str,
        user_id: int,
        book_id: str,
        now: datetime,
        current_progress: float,
    ) -> None:
        """
        Update session state after sync.

        Args:
            session_key: Session key.
            user_id: User identifier.
            book_id: Book identifier.
            now: Current timestamp.
            current_progress: Current progress percentage.
        """
        self.sessions[session_key] = ListeningSession(
            user_id=user_id,
            book_id=book_id,
            last_update=now,
            last_progress=current_progress,
            last_sync=now,
        )

    def _update_session_no_sync(
        self,
        session_key: str,
        user_id: int,
        book_id: str,
        now: datetime,
        current_progress: float,
    ) -> None:
        """
        Update session state without syncing (preserves last_sync).

        Args:
            session_key: Session key.
            user_id: User identifier.
            book_id: Book identifier.
            now: Current timestamp.
            current_progress: Current progress percentage.
        """
        existing_session = self.sessions.get(session_key)
        last_sync = existing_session.last_sync if existing_session else None

        self.sessions[session_key] = ListeningSession(
            user_id=user_id,
            book_id=book_id,
            last_update=now,
            last_progress=current_progress,
            last_sync=last_sync,
        )

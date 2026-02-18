"""
Synchronization layer exceptions.

Custom exception classes for sync operations including book mapping,
progress synchronization, and state management errors.
"""


class SyncError(Exception):
    """
    Base exception for all synchronization errors.

    This is the parent class for all sync-related exceptions.
    Catch this to handle any synchronization error generically.

    When raised:
        Any error during sync operations that doesn't fit
        a more specific exception type.

    What to do:
        - Log the error with full context (user, book, direction)
        - Mark sync operation as failed
        - Retry with backoff if transient error
        - Alert if persistent across multiple attempts

    Example:
        >>> try:
        ...     await sync_progress(user_id, mapping_id)
        ... except SyncError as e:
        ...     logger.error(f"Sync failed for user {user_id}: {e}")
        ...     await record_sync_failure(user_id, mapping_id)
    """


class BookMappingError(SyncError):
    """
    Failed to create or update book mapping.

    Raised when establishing or modifying the relationship between
    Audiobookshelf and BookWyrm book records fails.

    When raised:
        - No matching BookWyrm book found for ABS book
        - Ambiguous match (multiple candidates with similar confidence)
        - Database constraint violation (duplicate mapping)
        - Invalid book metadata prevents mapping

    What to do:
        - Log book details for manual review
        - Return 400 or 409 to API caller
        - Suggest manual mapping via API
        - Update matching algorithm if pattern emerges

    Example:
        >>> bw_books = await matcher.find_matches(abs_book)
        >>> if not bw_books:
        ...     raise BookMappingError(
        ...         f"No BookWyrm match found for '{abs_book.title}'"
        ...     )
        >>> # Caller should prompt user for manual book selection
    """


class ProgressSyncError(SyncError):
    """
    Failed to sync progress between systems.

    Raised when reading or writing progress data fails during
    synchronization operations.

    When raised:
        - BookWyrm session expired during progress update
        - Audiobookshelf WebSocket connection lost
        - Invalid progress values (negative, exceeds book length)
        - Network timeout during API call
        - Rate limit exceeded on external service

    What to do:
        - Retry with exponential backoff (transient errors)
        - Re-authenticate if session expired
        - Log for monitoring (detect system issues)
        - Return 502 Bad Gateway if external service down

    Example:
        >>> try:
        ...     await bookwyrm_client.update_progress(book_id, progress)
        ... except BookWyrmSessionExpired:
        ...     raise ProgressSyncError(
        ...         "BookWyrm session expired, re-authentication needed"
        ...     ) from None
        >>> # Caller should trigger re-login flow
    """


class StateError(SyncError):
    """
    Invalid sync state.

    Raised when sync state is inconsistent, corrupted, or violates
    state machine rules.

    When raised:
        - State transition not allowed (e.g., finished → reading)
        - Missing required state fields
        - State checksum/validation failed
        - Concurrent state modifications detected
        - State older than current (stale update)

    What to do:
        - Log current and attempted states
        - Reset state to known good value
        - Return 409 Conflict to API caller
        - Investigate if occurring frequently (data integrity issue)

    Example:
        >>> current_state = await get_sync_state(user_id, mapping_id)
        >>> if current_state.version > update.version:
        ...     raise StateError(
        ...         f"Stale state update detected: current version "
        ...         f"{current_state.version} > update version {update.version}"
        ...     )
        >>> # Caller should fetch latest state and retry
    """

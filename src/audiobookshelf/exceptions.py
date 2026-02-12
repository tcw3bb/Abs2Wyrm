"""
Custom exceptions for Audiobookshelf client.

Provides specific exception types for different error scenarios
to enable proper error handling and logging.
"""


class AudiobookshelfError(Exception):
    """Base exception for all Audiobookshelf-related errors."""

    pass


class AuthenticationError(AudiobookshelfError):
    """Raised when authentication fails."""

    pass


class WebSocketError(AudiobookshelfError):
    """Raised when WebSocket connection fails."""

    pass


class RateLimitError(AudiobookshelfError):
    """Raised when rate limit is exceeded."""

    pass

"""
BookWyrm client exceptions.

Custom exception classes for BookWyrm authentication and API errors.
"""


class BookWyrmError(Exception):
    """Base exception for all BookWyrm-related errors."""

    pass


class AuthenticationError(BookWyrmError):
    """Raised when authentication fails (login failures)."""

    pass


class SessionExpiredError(BookWyrmError):
    """Raised when BookWyrm session has expired."""

    pass


class CSRFError(BookWyrmError):
    """Raised when CSRF token is missing or invalid."""

    pass


class RateLimitError(BookWyrmError):
    """Raised when rate limit is exceeded."""

    def __init__(self, message: str, retry_after: int = 60):
        """
        Initialize rate limit error.

        Args:
            message: Error message.
            retry_after: Seconds to wait before retrying.
        """
        super().__init__(message)
        self.retry_after = retry_after

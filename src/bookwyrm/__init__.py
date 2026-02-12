"""
BookWyrm client package.

Provides session-based authentication and API client for BookWyrm.
"""

from src.bookwyrm.exceptions import (
    AuthenticationError,
    BookWyrmError,
    CSRFError,
    RateLimitError,
    SessionExpiredError,
)
from src.bookwyrm.models import BookWyrmBook, BookWyrmEdition, SearchResult
from src.bookwyrm.session_manager import BookWyrmSession

__all__ = [
    "BookWyrmError",
    "AuthenticationError",
    "SessionExpiredError",
    "CSRFError",
    "RateLimitError",
    "BookWyrmBook",
    "BookWyrmEdition",
    "SearchResult",
    "BookWyrmSession",
]

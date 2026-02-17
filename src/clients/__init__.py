"""
Client module for Audiobookshelf and BookWyrm API clients.

This module provides direct access to client classes with convenient
class methods for creating instances from User models.

Classes:
    AudiobookshelfClient: Client for Audiobookshelf API and WebSocket.
    BookWyrmClient: Client for BookWyrm API.

Example:
    >>> from src.clients import AudiobookshelfClient, BookWyrmClient
    >>> from src.config import get_settings
    >>> from src.database.models import User
    >>>
    >>> settings = get_settings()
    >>> user = get_user_from_db()
    >>>
    >>> abs_client = AudiobookshelfClient.from_user(user, settings.abs_url)
    >>> bookwyrm_client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)
"""

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient

__all__ = [
    "AudiobookshelfClient",
    "BookWyrmClient",
]

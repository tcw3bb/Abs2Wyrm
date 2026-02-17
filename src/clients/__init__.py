"""
Client factory module for creating authenticated API clients.

This module provides factory functions to create Audiobookshelf and BookWyrm
client instances from User models, handling credential decryption and proper
initialization automatically.

Functions:
    create_abs_client: Create an AudiobookshelfClient instance.
    create_bookwyrm_client: Create a BookWyrmClient instance.

Example:
    >>> from src.clients import create_abs_client, create_bookwyrm_client
    >>> from src.config import get_settings
    >>> from src.database.models import User
    >>>
    >>> settings = get_settings()
    >>> user = get_user_from_db()
    >>>
    >>> abs_client = create_abs_client(user, settings.abs_url)
    >>> bookwyrm_client = create_bookwyrm_client(user, settings.bookwyrm_domain)
"""

from src.clients.factory import create_abs_client, create_bookwyrm_client

__all__ = [
    "create_abs_client",
    "create_bookwyrm_client",
]

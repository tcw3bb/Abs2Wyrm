"""
Client factory module for creating Audiobookshelf and BookWyrm clients.

Provides factory functions to create client instances from User models,
handling password decryption and proper initialization.
"""

import logging
from typing import Optional

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession
from src.database.encryption import decrypt_password, EncryptionError
from src.database.models import User

logger = logging.getLogger(__name__)


def create_abs_client(
    user: User,
    abs_url: str,
    max_reconnect_attempts: int = 999,
) -> AudiobookshelfClient:
    """
    Create an AudiobookshelfClient instance for a user.

    Args:
        user: User model instance with encrypted credentials.
        abs_url: Base URL of the Audiobookshelf server.
        max_reconnect_attempts: Maximum WebSocket reconnection attempts.

    Returns:
        Configured AudiobookshelfClient instance.

    Raises:
        EncryptionError: If password decryption fails.
        ValueError: If neither password nor API key is available.

    Example:
        >>> from src.config import get_settings
        >>> settings = get_settings()
        >>> client = create_abs_client(user, settings.abs_url)
    """
    try:
        # Determine authentication method
        password: Optional[str] = None
        api_key: Optional[str] = None
        username: str = str(user.username)

        if user.abs_password is not None:
            password = decrypt_password(bytes(user.abs_password))
        elif user.abs_api_key is not None:
            api_key = decrypt_password(bytes(user.abs_api_key))
        else:
            raise ValueError(
                f"User {user.id} ({username}) has no ABS password or API key"
            )

        # Create and return client
        client = AudiobookshelfClient(
            base_url=abs_url,
            username=username if password else None,
            password=password,
            api_key=api_key,
            max_reconnect_attempts=max_reconnect_attempts,
        )

        logger.debug(
            f"Created AudiobookshelfClient for user {user.id} ({username})"
        )
        return client

    except EncryptionError as e:
        logger.error(
            f"Failed to decrypt credentials for user {user.id} ({user.username}): {e}"
        )
        raise
    except Exception as e:
        logger.error(
            f"Failed to create AudiobookshelfClient for user {user.id} "
            f"({user.username}): {e}",
            exc_info=True,
        )
        raise


def create_bookwyrm_client(
    user: User,
    bookwyrm_domain: str,
) -> BookWyrmClient:
    """
    Create a BookWyrmClient instance for a user.

    Args:
        user: User model instance with encrypted credentials.
        bookwyrm_domain: Domain of the BookWyrm instance (e.g., bookwyrm.social).

    Returns:
        Configured BookWyrmClient instance with authenticated session.

    Raises:
        EncryptionError: If password decryption fails.
        ValueError: If BookWyrm credentials are missing.

    Example:
        >>> from src.config import get_settings
        >>> settings = get_settings()
        >>> client = create_bookwyrm_client(user, settings.bookwyrm_domain)
    """
    try:
        # Validate credentials exist
        if not user.bookwyrm_username or not user.bookwyrm_password:
            raise ValueError(
                f"User {user.id} ({user.username}) has incomplete BookWyrm credentials"
            )

        # Decrypt password
        bookwyrm_password = decrypt_password(bytes(user.bookwyrm_password))
        bookwyrm_username = str(user.bookwyrm_username)

        # Create session
        bookwyrm_session = BookWyrmSession(
            domain=bookwyrm_domain,
            username=bookwyrm_username,
            password=bookwyrm_password,
        )

        # Create and return client
        client = BookWyrmClient(session=bookwyrm_session)

        logger.debug(
            f"Created BookWyrmClient for user {user.id} ({user.username})"
        )
        return client

    except EncryptionError as e:
        logger.error(
            f"Failed to decrypt BookWyrm credentials for user {user.id} "
            f"({user.username}): {e}"
        )
        raise
    except Exception as e:
        logger.error(
            f"Failed to create BookWyrmClient for user {user.id} "
            f"({user.username}): {e}",
            exc_info=True,
        )
        raise

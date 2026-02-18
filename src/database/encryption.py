"""
Encryption utilities for sensitive data.

Provides Fernet-based encryption/decryption for passwords and session cookies.
Supports key rotation by attempting decryption with multiple keys.
"""

import functools
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


class EncryptionError(Exception):
    """Raised when encryption or decryption fails."""


@functools.lru_cache(maxsize=1)
def _get_encryption_key() -> bytes:
    """
    Get encryption key from environment variable (cached).

    Returns:
        Encryption key as bytes.

    Raises:
        EncryptionError: If ENCRYPTION_KEY is not set or invalid.
    """
    key_str = os.getenv("ENCRYPTION_KEY")
    if not key_str:
        raise EncryptionError("ENCRYPTION_KEY environment variable not set")

    try:
        return key_str.encode()
    except Exception as e:
        raise EncryptionError(f"Invalid ENCRYPTION_KEY format: {e}") from e


def encrypt_password(plaintext: str) -> bytes:
    """
    Encrypt a password using Fernet.

    Args:
        plaintext: Password to encrypt.

    Returns:
        Encrypted password as bytes.

    Raises:
        EncryptionError: If encryption fails.
    """
    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        return fernet.encrypt(plaintext.encode())  # type: ignore[no-any-return]
    except Exception as e:
        logger.error(f"Password encryption failed: {e}")
        raise EncryptionError(f"Failed to encrypt password: {e}") from e


def decrypt_password(encrypted: bytes) -> str:
    """
    Decrypt a password using Fernet.

    Args:
        encrypted: Encrypted password bytes.

    Returns:
        Decrypted password as string.

    Raises:
        EncryptionError: If decryption fails.
    """
    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        decrypted = fernet.decrypt(encrypted)
        return decrypted.decode()  # type: ignore[no-any-return]
    except InvalidToken as e:
        logger.error("Invalid encryption token during password decryption")
        raise EncryptionError("Invalid encryption token") from e
    except Exception as e:
        logger.error(f"Password decryption failed: {e}")
        raise EncryptionError(f"Failed to decrypt password: {e}") from e


def encrypt_session(session_data: str) -> bytes:
    """
    Encrypt session cookie data using Fernet.

    Args:
        session_data: Session cookie string to encrypt.

    Returns:
        Encrypted session data as bytes.

    Raises:
        EncryptionError: If encryption fails.
    """
    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        return fernet.encrypt(session_data.encode())  # type: ignore[no-any-return]
    except Exception as e:
        logger.error(f"Session encryption failed: {e}")
        raise EncryptionError(f"Failed to encrypt session: {e}") from e


def decrypt_session(encrypted: bytes | None) -> str | None:
    """
    Decrypt session cookie data using Fernet.

    Args:
        encrypted: Encrypted session data bytes.

    Returns:
        Decrypted session string, or None if encrypted is None.

    Raises:
        EncryptionError: If decryption fails.
    """
    if encrypted is None:
        return None

    try:
        key = _get_encryption_key()
        fernet = Fernet(key)
        decrypted = fernet.decrypt(encrypted)
        return decrypted.decode()  # type: ignore[no-any-return]
    except InvalidToken as e:
        logger.error("Invalid encryption token during session decryption")
        raise EncryptionError("Invalid encryption token") from e
    except Exception as e:
        logger.error(f"Session decryption failed: {e}")
        raise EncryptionError(f"Failed to decrypt session: {e}") from e


def decrypt_data_with_rotation(encrypted_data: bytes, keys: list[bytes]) -> str:
    """
    Decrypt data with key rotation support.

    Attempts to decrypt with each key in order until one succeeds.
    This supports migrating from old keys to new keys without service disruption.

    Args:
        encrypted_data: Data to decrypt.
        keys: List of encryption keys to try, ordered by preference
              (current key first, then legacy keys).

    Returns:
        Decrypted data as string.

    Raises:
        EncryptionError: If decryption fails with all keys.

    Example:
        >>> from src.config import get_settings
        >>> settings = get_settings()
        >>> keys = settings.get_fernet_keys()  # [current, legacy1, legacy2, ...]
        >>> plaintext = decrypt_data_with_rotation(encrypted_password, keys)
    """
    if not keys:
        raise EncryptionError("No encryption keys provided")

    last_error: Exception | None = None

    for i, key in enumerate(keys):
        try:
            fernet = Fernet(key)
            decrypted = fernet.decrypt(encrypted_data)
            plaintext = decrypted.decode()

            # Log if using legacy key (not the first one)
            if i > 0:
                logger.info(
                    f"Successfully decrypted data with legacy key #{i} - "
                    "consider re-encrypting with current key"
                )

            return plaintext  # type: ignore[no-any-return]
        except InvalidToken:
            # This key didn't work, try next one
            last_error = InvalidToken("Invalid token for this key")
            continue
        except Exception as e:
            # Unexpected error, log but continue trying other keys
            logger.warning(f"Unexpected error with key #{i}: {e}")
            last_error = e
            continue

    # All keys failed
    error_msg = f"Failed to decrypt with {len(keys)} key(s)"
    if last_error:
        logger.error(f"{error_msg}: {last_error}")
        raise EncryptionError(f"{error_msg}") from last_error
    logger.error(error_msg)
    raise EncryptionError(error_msg)

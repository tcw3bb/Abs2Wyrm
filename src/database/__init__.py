"""
Database package.

Exports models, session management, and encryption utilities.
"""

from src.database.encryption import (
    EncryptionError,
    decrypt_password,
    decrypt_session,
    encrypt_password,
    encrypt_session,
)
from src.database.models import Base, BookMapping, SyncLog, SyncState, User
from src.database.session import close_db, get_db, init_db


__all__ = [
    # Models
    "Base",
    "User",
    "BookMapping",
    "SyncState",
    "SyncLog",
    # Session management
    "get_db",
    "init_db",
    "close_db",
    # Encryption
    "encrypt_password",
    "decrypt_password",
    "encrypt_session",
    "decrypt_session",
    "EncryptionError",
]

"""
Unit tests for encryption module.

Tests Fernet-based encryption/decryption of passwords and sessions.
"""

import os

import pytest
from cryptography.fernet import Fernet

from src.database.encryption import (
    EncryptionError,
    _get_encryption_key,
    decrypt_data_with_rotation,
    decrypt_password,
    decrypt_session,
    encrypt_password,
    encrypt_session,
)


@pytest.fixture
def test_encryption_key():
    """Generate a test encryption key."""
    key = Fernet.generate_key()
    original_key = os.getenv("ENCRYPTION_KEY")
    os.environ["ENCRYPTION_KEY"] = key.decode()
    _get_encryption_key.cache_clear()
    yield key
    if original_key:
        os.environ["ENCRYPTION_KEY"] = original_key
    else:
        del os.environ["ENCRYPTION_KEY"]
    _get_encryption_key.cache_clear()


def test_encrypt_decrypt_password(test_encryption_key):
    """Test password encryption and decryption."""
    password = "test_password_123"
    encrypted = encrypt_password(password)

    assert isinstance(encrypted, bytes)
    assert encrypted != password.encode()

    decrypted = decrypt_password(encrypted)
    assert decrypted == password


def test_encrypt_decrypt_session(test_encryption_key):
    """Test session encryption and decryption."""
    session_data = "sessionid=abc123; csrftoken=xyz789"
    encrypted = encrypt_session(session_data)

    assert isinstance(encrypted, bytes)
    assert encrypted != session_data.encode()

    decrypted = decrypt_session(encrypted)
    assert decrypted == session_data


def test_decrypt_session_none(test_encryption_key):
    """Test decrypting None session returns None."""
    result = decrypt_session(None)
    assert result is None


def test_encryption_without_key():
    """Test encryption fails without ENCRYPTION_KEY."""
    if "ENCRYPTION_KEY" in os.environ:
        del os.environ["ENCRYPTION_KEY"]

    # Clear cached key to force fresh environment lookup.
    _get_encryption_key.cache_clear()

    with pytest.raises(EncryptionError, match="ENCRYPTION_KEY environment variable"):
        encrypt_password("test")


def test_decrypt_invalid_token(test_encryption_key):
    """Test decryption fails with invalid token."""
    invalid_data = b"not_encrypted_data"

    with pytest.raises(EncryptionError, match="Invalid encryption token"):
        decrypt_password(invalid_data)


def test_decrypt_with_wrong_key(test_encryption_key):
    """Test decryption fails with wrong key."""
    password = "test_password"
    encrypted = encrypt_password(password)

    # Change the encryption key
    new_key = Fernet.generate_key()
    os.environ["ENCRYPTION_KEY"] = new_key.decode()
    _get_encryption_key.cache_clear()

    with pytest.raises(EncryptionError):
        decrypt_password(encrypted)


def test_decrypt_with_rotation_single_key():
    """Test rotation decryption with single key."""
    key = Fernet.generate_key()
    fernet = Fernet(key)
    plaintext = "test_password_123"
    encrypted = fernet.encrypt(plaintext.encode())

    # Decrypt with single key
    result = decrypt_data_with_rotation(encrypted, [key])
    assert result == plaintext


def test_decrypt_with_rotation_current_key():
    """Test rotation decryption succeeds with current key."""
    current_key = Fernet.generate_key()
    legacy_key = Fernet.generate_key()

    fernet = Fernet(current_key)
    plaintext = "encrypted_with_current"
    encrypted = fernet.encrypt(plaintext.encode())

    # Should decrypt with current key (first in list)
    result = decrypt_data_with_rotation(encrypted, [current_key, legacy_key])
    assert result == plaintext


def test_decrypt_with_rotation_legacy_key():
    """Test rotation decryption falls back to legacy key."""
    current_key = Fernet.generate_key()
    legacy_key = Fernet.generate_key()

    # Encrypt with legacy key
    fernet = Fernet(legacy_key)
    plaintext = "encrypted_with_legacy"
    encrypted = fernet.encrypt(plaintext.encode())

    # Should fall back to legacy key (second in list)
    result = decrypt_data_with_rotation(encrypted, [current_key, legacy_key])
    assert result == plaintext


def test_decrypt_with_rotation_multiple_legacy_keys():
    """Test rotation with multiple legacy keys."""
    key1 = Fernet.generate_key()
    key2 = Fernet.generate_key()
    key3 = Fernet.generate_key()

    # Encrypt with third key
    fernet = Fernet(key3)
    plaintext = "encrypted_with_key3"
    encrypted = fernet.encrypt(plaintext.encode())

    # Should try keys in order and succeed with third
    result = decrypt_data_with_rotation(encrypted, [key1, key2, key3])
    assert result == plaintext


def test_decrypt_with_rotation_no_keys():
    """Test rotation fails with no keys provided."""
    encrypted = b"some_encrypted_data"

    with pytest.raises(EncryptionError, match="No encryption keys provided"):
        decrypt_data_with_rotation(encrypted, [])


def test_decrypt_with_rotation_all_keys_fail():
    """Test rotation fails when all keys are wrong."""
    key1 = Fernet.generate_key()
    key2 = Fernet.generate_key()
    wrong_key = Fernet.generate_key()

    # Encrypt with different key not in rotation list
    fernet = Fernet(wrong_key)
    plaintext = "test_data"
    encrypted = fernet.encrypt(plaintext.encode())

    # Should fail with all provided keys
    with pytest.raises(EncryptionError, match="Failed to decrypt with 2 key"):
        decrypt_data_with_rotation(encrypted, [key1, key2])


def test_decrypt_with_rotation_invalid_data():
    """Test rotation fails with invalid encrypted data."""
    key = Fernet.generate_key()
    invalid_data = b"not_valid_encrypted_data"

    with pytest.raises(EncryptionError, match="Failed to decrypt"):
        decrypt_data_with_rotation(invalid_data, [key])

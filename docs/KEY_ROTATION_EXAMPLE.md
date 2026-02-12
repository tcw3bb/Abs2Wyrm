# Encryption Key Rotation Example

This document provides a practical example of implementing encryption key rotation in your application code.

## Overview

Key rotation support allows you to:
1. Migrate from old encryption keys to new ones
2. Support multiple keys during transition
3. Gradually re-encrypt data without service disruption

## Example Implementation

### Basic Rotation Support

Here's how to use the rotation-aware decryption in your code:

```python
from src.config import get_settings
from src.database.encryption import decrypt_data_with_rotation, encrypt_password

# Get all keys (current + legacy)
settings = get_settings()
keys = settings.get_fernet_keys()  # Returns [current_key, legacy_key1, legacy_key2, ...]

# Decrypt with rotation support
# Will try current key first, then fall back to legacy keys
plaintext_password = decrypt_data_with_rotation(encrypted_password_bytes, keys)
```

### Complete User Authentication Example

Here's a complete example showing how to handle user authentication with key rotation:

```python
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from src.config import get_settings
from src.database.encryption import (
    decrypt_data_with_rotation,
    encrypt_password,
)
from src.database.models import User


async def authenticate_user_with_rotation(
    session: AsyncSession,
    username: str,
    password: str
) -> Optional[User]:
    """
    Authenticate user and re-encrypt password if using legacy key.

    This function demonstrates:
    1. Loading user from database
    2. Decrypting password with rotation support
    3. Verifying credentials
    4. Re-encrypting with current key if legacy key was used
    """
    settings = get_settings()
    keys = settings.get_fernet_keys()

    # Load user
    user = await session.query(User).filter_by(username=username).first()
    if not user:
        return None

    # Decrypt password with rotation support
    try:
        stored_password = decrypt_data_with_rotation(
            user.bookwyrm_password_encrypted,
            keys
        )
    except Exception as e:
        logger.error(f"Failed to decrypt password for user {username}: {e}")
        return None

    # Verify credentials
    if stored_password != password:
        return None

    # If we're here, authentication succeeded
    # Check if we need to re-encrypt with current key
    if len(keys) > 1:
        # We have legacy keys, check if decryption used them
        current_key = keys[0]
        try:
            # Try to decrypt with current key only
            from cryptography.fernet import Fernet
            fernet = Fernet(current_key)
            fernet.decrypt(user.bookwyrm_password_encrypted)
            # Success - already using current key
        except Exception:
            # Failed - was encrypted with legacy key
            # Re-encrypt with current key
            logger.info(f"Re-encrypting password for user {username} with current key")
            user.bookwyrm_password_encrypted = encrypt_password(password)
            await session.commit()

    return user
```

### Session Cookie Rotation Example

Similarly for session cookies:

```python
from src.database.encryption import decrypt_data_with_rotation, encrypt_session


async def load_user_session_with_rotation(
    session: AsyncSession,
    user_id: str
) -> Optional[str]:
    """
    Load and decrypt user session cookie with rotation support.
    """
    settings = get_settings()
    keys = settings.get_fernet_keys()

    # Load user
    user = await session.query(User).filter_by(id=user_id).first()
    if not user or not user.bookwyrm_session_encrypted:
        return None

    # Decrypt with rotation support
    try:
        session_cookie = decrypt_data_with_rotation(
            user.bookwyrm_session_encrypted,
            keys
        )
    except Exception as e:
        logger.error(f"Failed to decrypt session for user {user_id}: {e}")
        return None

    # Re-encrypt if needed (same pattern as password example)
    if len(keys) > 1:
        current_key = keys[0]
        try:
            from cryptography.fernet import Fernet
            fernet = Fernet(current_key)
            fernet.decrypt(user.bookwyrm_session_encrypted)
        except Exception:
            logger.info(f"Re-encrypting session for user {user_id}")
            user.bookwyrm_session_encrypted = encrypt_session(session_cookie)
            await session.commit()

    return session_cookie
```

## Configuration Examples

### Single Key (No Rotation)

`.env` file:
```bash
ENCRYPTION_KEY=VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE=
```

Code behavior:
- `get_fernet_keys()` returns 1 key
- Decryption uses only current key
- No rotation needed

### With Legacy Keys (Active Rotation)

`.env` file:
```bash
# Current key (for new encryptions)
ENCRYPTION_KEY=NEW_KEY_HERE

# Old keys (for decryption only)
LEGACY_ENCRYPTION_KEYS=OLD_KEY_1,OLD_KEY_2
```

Code behavior:
- `get_fernet_keys()` returns 3 keys
- Decryption tries NEW_KEY first, then OLD_KEY_1, then OLD_KEY_2
- New encryptions use NEW_KEY
- Old data gradually re-encrypted on access

### Using Key File

`.env` file:
```bash
ENCRYPTION_KEY_FILE=/etc/secrets/encryption.key
LEGACY_ENCRYPTION_KEYS=OLD_KEY_1,OLD_KEY_2
```

Code behavior:
- Current key loaded from file
- Legacy keys from environment variable
- Same rotation behavior

## Testing Rotation

### Unit Test Example

```python
import pytest
from cryptography.fernet import Fernet
from src.database.encryption import decrypt_data_with_rotation, encrypt_password


def test_password_rotation():
    """Test password decryption with key rotation."""
    # Generate keys
    old_key = Fernet.generate_key()
    new_key = Fernet.generate_key()

    # Encrypt password with old key
    old_fernet = Fernet(old_key)
    password = "test_password_123"
    encrypted = old_fernet.encrypt(password.encode())

    # Decrypt with rotation (new key first, old key second)
    decrypted = decrypt_data_with_rotation(encrypted, [new_key, old_key])

    # Should succeed with old key
    assert decrypted == password

    # Re-encrypt with new key
    new_encrypted = encrypt_password(password)

    # Verify can decrypt with new key
    new_fernet = Fernet(new_key)
    new_decrypted = new_fernet.decrypt(new_encrypted).decode()
    assert new_decrypted == password
```

### Integration Test Example

```python
import pytest
from cryptography.fernet import Fernet
from src.config import get_settings, reset_settings


@pytest.mark.asyncio
async def test_user_login_with_rotation(db_session, monkeypatch):
    """Test user login works with key rotation."""
    # Setup: User encrypted with old key
    old_key = Fernet.generate_key()
    old_fernet = Fernet(old_key)
    password = "user_password"
    encrypted_password = old_fernet.encrypt(password.encode())

    # Create user with old key
    user = User(
        username="testuser",
        bookwyrm_password_encrypted=encrypted_password
    )
    db_session.add(user)
    await db_session.commit()

    # Configure new key with old as legacy
    new_key = Fernet.generate_key()
    monkeypatch.setenv("ENCRYPTION_KEY", new_key.decode())
    monkeypatch.setenv("LEGACY_ENCRYPTION_KEYS", old_key.decode())
    reset_settings()

    # Authenticate - should work with rotation
    authenticated_user = await authenticate_user_with_rotation(
        db_session,
        "testuser",
        password
    )

    assert authenticated_user is not None
    assert authenticated_user.username == "testuser"

    # Verify password was re-encrypted with new key
    new_fernet = Fernet(new_key)
    decrypted = new_fernet.decrypt(authenticated_user.bookwyrm_password_encrypted)
    assert decrypted.decode() == password
```

## Best Practices

### 1. Always Use Rotation-Aware Functions

```python
# ❌ BAD - No rotation support
from src.database.encryption import decrypt_password
plaintext = decrypt_password(encrypted_bytes)

# ✅ GOOD - Rotation support
from src.config import get_settings
from src.database.encryption import decrypt_data_with_rotation

settings = get_settings()
keys = settings.get_fernet_keys()
plaintext = decrypt_data_with_rotation(encrypted_bytes, keys)
```

### 2. Re-encrypt on Write

When you have the plaintext (e.g., during login), re-encrypt with current key:

```python
if len(keys) > 1:  # Have legacy keys
    # Re-encrypt with current key
    user.bookwyrm_password_encrypted = encrypt_password(plaintext_password)
    await session.commit()
```

### 3. Monitor Legacy Key Usage

Log when legacy keys are used:

```python
# Already built into decrypt_data_with_rotation
# Check logs for:
# "Successfully decrypted data with legacy key #N"
```

### 4. Remove Legacy Keys After Migration

Once logs show no legacy key usage:

1. Remove `LEGACY_ENCRYPTION_KEYS` from `.env`
2. Restart service
3. Monitor for decryption errors
4. If errors occur, restore legacy keys and investigate

## Common Patterns

### Lazy Re-encryption (Recommended)

Re-encrypt data when accessed, not all at once:

```python
async def get_user_password(user: User) -> str:
    """Get user password, re-encrypting if needed."""
    settings = get_settings()
    keys = settings.get_fernet_keys()

    # Decrypt with rotation
    password = decrypt_data_with_rotation(user.bookwyrm_password_encrypted, keys)

    # Re-encrypt if using legacy key
    if len(keys) > 1 and not is_encrypted_with_current_key(user.bookwyrm_password_encrypted, keys[0]):
        user.bookwyrm_password_encrypted = encrypt_password(password)
        # Session commit happens in caller

    return password


def is_encrypted_with_current_key(encrypted_data: bytes, current_key: bytes) -> bool:
    """Check if data is encrypted with current key."""
    try:
        from cryptography.fernet import Fernet
        fernet = Fernet(current_key)
        fernet.decrypt(encrypted_data)
        return True
    except Exception:
        return False
```

### Batch Re-encryption (For Scheduled Jobs)

Re-encrypt all data in background job:

```python
async def reencrypt_all_users():
    """Background job to re-encrypt all user data with current key."""
    settings = get_settings()
    keys = settings.get_fernet_keys()

    if len(keys) == 1:
        logger.info("No legacy keys configured, skipping re-encryption")
        return

    current_key = keys[0]
    reencrypted_count = 0

    async with get_db() as session:
        users = await session.query(User).all()

        for user in users:
            # Check if password needs re-encryption
            if user.bookwyrm_password_encrypted:
                password = decrypt_data_with_rotation(user.bookwyrm_password_encrypted, keys)
                if not is_encrypted_with_current_key(user.bookwyrm_password_encrypted, current_key):
                    user.bookwyrm_password_encrypted = encrypt_password(password)
                    reencrypted_count += 1

            # Same for session
            if user.bookwyrm_session_encrypted:
                session_data = decrypt_data_with_rotation(user.bookwyrm_session_encrypted, keys)
                if not is_encrypted_with_current_key(user.bookwyrm_session_encrypted, current_key):
                    user.bookwyrm_session_encrypted = encrypt_session(session_data)
                    reencrypted_count += 1

        await session.commit()

    logger.info(f"Re-encrypted {reencrypted_count} items")
```

## Troubleshooting

### "Failed to decrypt with N keys"

**Cause**: None of the configured keys can decrypt the data.

**Solutions**:
1. Check if you have the correct legacy keys
2. Verify key format (base64, no extra whitespace)
3. Check if data was encrypted with a different key entirely

### Decryption succeeds but with wrong data

**Cause**: Using wrong key that happens to decrypt without error.

**Solution**: This shouldn't happen with Fernet (includes authentication), but if it does:
1. Verify key order in `LEGACY_ENCRYPTION_KEYS`
2. Check for key mixing between environments

### Performance issues with many legacy keys

**Cause**: Trying many keys for each decryption.

**Solution**:
1. Prioritize re-encryption (lazy or batch)
2. Remove legacy keys once migration complete
3. Monitor and set timeline for migration

---

**See also:**
- [KEY_MANAGEMENT.md](./KEY_MANAGEMENT.md) - Complete key management guide
- [CLAUDE.md](../CLAUDE.md) - Encryption patterns

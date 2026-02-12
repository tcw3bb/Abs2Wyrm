# Encryption Key Management - Quick Reference

One-page reference for common encryption key management tasks.

## Generate a New Key

```bash
# Print to console
python scripts/generate_key.py

# Add to .env file
python scripts/generate_key.py --env >> .env

# Save to secure file
python scripts/generate_key.py --output /etc/secrets/encryption.key
```

## Configuration

### Basic Setup (Single Key)
```bash
# .env
ENCRYPTION_KEY=VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE=
```

### With Key File
```bash
# .env
ENCRYPTION_KEY_FILE=/etc/secrets/encryption.key
```

### With Key Rotation
```bash
# .env
ENCRYPTION_KEY=new_key_here
LEGACY_ENCRYPTION_KEYS=old_key1,old_key2
```

## Code Usage

### Basic Encryption (No Rotation)
```python
from src.database.encryption import encrypt_password, decrypt_password

# Encrypt
encrypted = encrypt_password("my_password")

# Decrypt
password = decrypt_password(encrypted)
```

### With Rotation Support
```python
from src.config import get_settings
from src.database.encryption import decrypt_data_with_rotation, encrypt_password

# Get all keys (current + legacy)
settings = get_settings()
keys = settings.get_fernet_keys()

# Decrypt with rotation support
password = decrypt_data_with_rotation(encrypted_password, keys)

# Re-encrypt with current key
new_encrypted = encrypt_password(password)
```

### Check If Using Current Key
```python
from cryptography.fernet import Fernet

def is_encrypted_with_current_key(encrypted_data: bytes, current_key: bytes) -> bool:
    try:
        fernet = Fernet(current_key)
        fernet.decrypt(encrypted_data)
        return True
    except:
        return False
```

## Key Rotation Steps

1. **Backup**: `cp /data/sync.db /data/sync.db.backup`
2. **Generate**: `python scripts/generate_key.py`
3. **Configure**:
   ```bash
   LEGACY_ENCRYPTION_KEYS=old_key
   ENCRYPTION_KEY=new_key
   ```
4. **Restart**: `docker-compose restart sync-service`
5. **Monitor**: `docker-compose logs | grep "legacy key"`
6. **Cleanup**: Remove `LEGACY_ENCRYPTION_KEYS` after migration

## Testing

```bash
# Run encryption tests
pytest tests/unit/test_encryption.py -v

# Run config tests
pytest tests/test_config.py -v

# Test key generation
python scripts/generate_key.py

# Test key rotation (stub)
python scripts/rotate_key.py --old-key OLD --new-key NEW
```

## Common Issues

### "Invalid encryption key format"
**Fix**: Generate valid key: `python scripts/generate_key.py`

### "Invalid encryption token"
**Fix**: Add old key to `LEGACY_ENCRYPTION_KEYS`

### "Key file not found"
**Fix**: Verify path in `ENCRYPTION_KEY_FILE` exists

### Slow decryption with many keys
**Fix**: Re-encrypt data with current key, remove old legacy keys

## Monitoring

### Check for legacy key usage:
```bash
docker-compose logs sync-service | grep "legacy key"
```

### Count legacy decryptions:
```bash
docker-compose logs sync-service | grep -c "legacy key #"
```

## Security Checklist

- [ ] Generated key with `scripts/generate_key.py`
- [ ] Key file has 0600 permissions
- [ ] `.env` has 0600 permissions
- [ ] `.env` in `.gitignore`
- [ ] Different keys for dev/staging/prod
- [ ] Rotation schedule defined
- [ ] Backup includes encryption keys
- [ ] Monitoring for legacy key usage
- [ ] Access control for production keys

## File Permissions

```bash
# Set secure permissions
chmod 600 .env
chmod 600 /etc/secrets/encryption.key

# Verify
ls -l .env
# Should show: -rw-------
```

## Documentation

- **Full Guide**: [KEY_MANAGEMENT.md](./KEY_MANAGEMENT.md)
- **Examples**: [KEY_ROTATION_EXAMPLE.md](./KEY_ROTATION_EXAMPLE.md)
- **Summary**: [ENCRYPTION_KEY_MANAGEMENT_SUMMARY.md](./ENCRYPTION_KEY_MANAGEMENT_SUMMARY.md)

## Scripts

- **`scripts/generate_key.py`**: Generate new encryption keys
- **`scripts/rotate_key.py`**: Key rotation tool (stub)

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ENCRYPTION_KEY` | Yes | Current encryption key |
| `ENCRYPTION_KEY_FILE` | No | Path to key file (overrides ENCRYPTION_KEY) |
| `LEGACY_ENCRYPTION_KEYS` | No | Comma-separated old keys for rotation |

## Functions

### Encryption
- `encrypt_password(plaintext: str) -> bytes`
- `encrypt_session(session_data: str) -> bytes`

### Decryption
- `decrypt_password(encrypted: bytes) -> str`
- `decrypt_session(encrypted: Optional[bytes]) -> Optional[str]`
- `decrypt_data_with_rotation(encrypted: bytes, keys: list[bytes]) -> str`

### Configuration
- `get_settings() -> Settings`
- `settings.get_fernet_keys() -> list[bytes]`

## Quick Troubleshooting

| Symptom | Likely Cause | Solution |
|---------|-------------|----------|
| "ENCRYPTION_KEY must be set" | Missing key | Generate and add to .env |
| "Invalid encryption key format" | Wrong format | Use generate_key.py |
| "Invalid encryption token" | Wrong key | Add old key to LEGACY_ENCRYPTION_KEYS |
| "Key file not found" | Bad path | Check ENCRYPTION_KEY_FILE path |
| Decryption errors after rotation | Missing legacy key | Add to LEGACY_ENCRYPTION_KEYS |
| Service won't start | Invalid key | Validate key format |

---

**TIP**: Always backup database before key rotation!
**TIP**: Test rotation in dev/staging before production!
**TIP**: Monitor logs for "legacy key" to track migration progress!

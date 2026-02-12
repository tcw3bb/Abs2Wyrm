# Encryption Key Management

Comprehensive guide to managing encryption keys for the Audiobook-Storygraph sync service.

## Table of Contents

- [Overview](#overview)
- [Key Generation](#key-generation)
- [Storage Options](#storage-options)
- [Key Rotation](#key-rotation)
- [Security Best Practices](#security-best-practices)
- [Troubleshooting](#troubleshooting)
- [Recovery Procedures](#recovery-procedures)

## Overview

The sync service uses **Fernet symmetric encryption** to protect sensitive data:
- User passwords for BookWyrm
- Session cookies
- API tokens (future)

Fernet provides:
- **Strong encryption**: AES-128 in CBC mode with HMAC authentication
- **Timestamp validation**: Built-in expiration support
- **Safe defaults**: No configuration needed, cryptographically secure

### What Gets Encrypted

| Data | Storage Location | Purpose |
|------|------------------|---------|
| BookWyrm passwords | `users.bookwyrm_password_encrypted` | User authentication |
| Session cookies | `users.bookwyrm_session_encrypted` | Persistent sessions |
| Future: ABS tokens | TBD | API authentication |

## Key Generation

### Quick Start

Generate a new encryption key:

```bash
# Generate and print to screen
python scripts/generate_key.py

# Generate for .env file
python scripts/generate_key.py --env >> .env

# Generate to secure file
python scripts/generate_key.py --output /etc/secrets/encryption.key
```

### Manual Generation

Using Python directly:

```python
from cryptography.fernet import Fernet
key = Fernet.generate_key()
print(key.decode())
```

Using OpenSSL:

```bash
# NOT RECOMMENDED - use scripts/generate_key.py instead
dd if=/dev/urandom bs=32 count=1 2>/dev/null | base64
```

### Key Format

Fernet keys are:
- **Length**: 32 bytes (256 bits)
- **Encoding**: URL-safe base64
- **Example**: `7eW8zF3xQ9vR2nK4mP1jL6hS5tA8bC0dE3fG7iH9jK8=`

## Storage Options

### Option 1: Environment Variable (Recommended for Docker)

Add to `.env` file:

```bash
ENCRYPTION_KEY=7eW8zF3xQ9vR2nK4mP1jL6hS5tA8bC0dE3fG7iH9jK8=
```

**Pros:**
- Simple configuration
- Works with Docker/docker-compose
- Easy to update via .env file

**Cons:**
- Key visible in process environment
- Must secure .env file permissions

**Setup:**

```bash
# Generate key
python scripts/generate_key.py --env >> .env

# Secure .env file
chmod 600 .env
```

### Option 2: Key File (Recommended for Production)

Store key in a separate file with restricted permissions.

**Configuration:**

Add to `.env`:

```bash
ENCRYPTION_KEY_FILE=/etc/secrets/encryption.key
```

**Setup:**

```bash
# Generate key to file
sudo python scripts/generate_key.py --output /etc/secrets/encryption.key

# Verify permissions
ls -l /etc/secrets/encryption.key
# Should show: -rw------- (600)

# Set ownership (if running as specific user)
sudo chown appuser:appuser /etc/secrets/encryption.key
```

**Pros:**
- Key not in environment variables
- Easier to manage with secrets managers
- Better audit trail

**Cons:**
- Requires file system access
- More complex container setup

### Option 3: Secrets Manager (Enterprise)

Use HashiCorp Vault, AWS Secrets Manager, or similar.

**Example with Vault:**

```bash
# Store key in Vault
vault kv put secret/audiobook-sync encryption_key=<key>

# Retrieve at runtime
export ENCRYPTION_KEY=$(vault kv get -field=encryption_key secret/audiobook-sync)
```

**Pros:**
- Centralized secret management
- Automatic rotation support
- Audit logging
- Access control

**Cons:**
- Requires additional infrastructure
- More complex setup

### Option 4: Docker Secrets (Docker Swarm)

Use Docker's built-in secrets management.

**docker-compose.yml:**

```yaml
services:
  sync-service:
    image: audiobook-sync:latest
    secrets:
      - encryption_key
    environment:
      ENCRYPTION_KEY_FILE: /run/secrets/encryption_key

secrets:
  encryption_key:
    file: ./secrets/encryption.key
```

**Pros:**
- Native Docker integration
- Secure by default
- No files in container image

**Cons:**
- Requires Docker Swarm
- Not available in docker-compose (standalone)

## Key Rotation

Key rotation is essential for security hygiene and recovery from potential compromise.

### When to Rotate

Rotate encryption keys:
- **Regularly**: Every 90-365 days (define your policy)
- **After compromise**: Immediately if key may be exposed
- **Staff changes**: When admin staff leave
- **Compliance**: As required by security standards

### Rotation Process

#### Current Implementation (Manual)

The `scripts/rotate_key.py` is currently a stub. Use this manual process:

**Step 1: Backup Database**

```bash
# Backup current database
cp /data/sync.db /data/sync.db.backup.$(date +%Y%m%d)

# Verify backup
ls -lh /data/sync.db*
```

**Step 2: Generate New Key**

```bash
# Generate new key
python scripts/generate_key.py

# Save output - you'll need it shortly
```

**Step 3: Configure Key Rotation Support**

Add old key to `.env`:

```bash
# Old key (current)
LEGACY_ENCRYPTION_KEYS=7eW8zF3xQ9vR2nK4mP1jL6hS5tA8bC0dE3fG7iH9jK8=

# New key (from step 2)
ENCRYPTION_KEY=NEW_KEY_HERE
```

**Step 4: Restart Service**

```bash
# Restart to load new configuration
docker-compose restart sync-service

# Verify service started
docker-compose logs sync-service
```

**Step 5: Force User Re-authentication**

With rotation support, the service will:
1. Try to decrypt with current key (ENCRYPTION_KEY)
2. Fall back to legacy keys if needed
3. Re-encrypt with new key on next write

To complete rotation, users must re-authenticate:

```bash
# Via API
curl -X POST http://localhost:8000/api/users/{user_id}/refresh-auth

# Or users can log out and log back in
```

**Step 6: Verify Rotation**

Check logs to confirm re-encryption:

```bash
docker-compose logs sync-service | grep "re-encrypted"
```

**Step 7: Remove Old Key**

Once all data is re-encrypted (verify in logs):

```bash
# Remove LEGACY_ENCRYPTION_KEYS from .env
# Keep only ENCRYPTION_KEY

# Restart service
docker-compose restart sync-service
```

#### Future Implementation (Automated)

The `scripts/rotate_key.py` will be fully implemented to:
1. Connect to database
2. Decrypt all sensitive data with old key
3. Re-encrypt with new key
4. Update database atomically
5. Verify integrity

**Usage (when implemented):**

```bash
# Dry run to test
python scripts/rotate_key.py \
  --old-key <old-key> \
  --new-key <new-key> \
  --dry-run

# Perform rotation
python scripts/rotate_key.py \
  --old-key-file /old/encryption.key \
  --new-key-file /new/encryption.key
```

### Emergency Key Rotation

If key is compromised:

1. **Immediately**: Generate new key
2. **Immediately**: Update `ENCRYPTION_KEY` in .env
3. **Immediately**: Restart service
4. **Force re-authentication**: All users must log in again
5. **Investigate**: Review logs for unauthorized access
6. **Notify**: Inform affected users

## Security Best Practices

### Key Generation

- ✅ **DO**: Use `scripts/generate_key.py` or `Fernet.generate_key()`
- ✅ **DO**: Generate unique keys per environment (dev/staging/prod)
- ❌ **DON'T**: Use weak random sources (timestamp, predictable seeds)
- ❌ **DON'T**: Reuse keys across projects

### Key Storage

- ✅ **DO**: Restrict file permissions (chmod 600)
- ✅ **DO**: Use secrets managers in production
- ✅ **DO**: Encrypt backups containing encrypted data
- ❌ **DON'T**: Commit keys to version control
- ❌ **DON'T**: Log keys in application logs
- ❌ **DON'T**: Include keys in error messages

### Key Distribution

- ✅ **DO**: Use secure channels (SSH, encrypted email)
- ✅ **DO**: Verify recipient before sharing
- ✅ **DO**: Use temporary secrets for initial setup
- ❌ **DON'T**: Send keys via Slack/chat
- ❌ **DON'T**: Email keys unencrypted
- ❌ **DON'T**: Share production keys with developers

### Access Control

- ✅ **DO**: Limit who can access production keys
- ✅ **DO**: Use separate keys per environment
- ✅ **DO**: Audit key access regularly
- ❌ **DON'T**: Share keys between team members
- ❌ **DON'T**: Use production keys in development

### Monitoring

- ✅ **DO**: Monitor for decryption failures
- ✅ **DO**: Alert on key rotation failures
- ✅ **DO**: Track key age and rotation dates
- ❌ **DON'T**: Log decrypted data
- ❌ **DON'T**: Ignore repeated decryption errors

## Troubleshooting

### "Invalid encryption key format"

**Cause**: Key is not a valid Fernet key.

**Solution**:
```bash
# Validate key format
python -c "from cryptography.fernet import Fernet; Fernet(b'YOUR_KEY')"

# Generate new valid key
python scripts/generate_key.py
```

### "Invalid encryption token"

**Cause**: Data encrypted with different key.

**Solutions**:

1. **Check if key changed**:
   ```bash
   # Compare current key to backup
   diff .env .env.backup
   ```

2. **Enable legacy key support**:
   ```bash
   # Add old key to .env
   LEGACY_ENCRYPTION_KEYS=old_key_here
   ```

3. **Restore from backup**:
   ```bash
   # Restore database with matching key
   cp /data/sync.db.backup /data/sync.db
   docker-compose restart sync-service
   ```

### Decryption Fails After Rotation

**Cause**: Service not using legacy keys.

**Solution**:
```bash
# Verify LEGACY_ENCRYPTION_KEYS in .env
cat .env | grep LEGACY_ENCRYPTION_KEYS

# Check logs for rotation support
docker-compose logs sync-service | grep "rotation"

# Verify Settings class loaded legacy keys
docker-compose exec sync-service python -c "
from src.config import get_settings
settings = get_settings()
print(f'Legacy keys configured: {settings.legacy_encryption_keys is not None}')
"
```

### Service Won't Start After Key Change

**Cause**: Invalid key or missing key.

**Solution**:
```bash
# Check service logs
docker-compose logs sync-service

# Validate .env file
cat .env | grep ENCRYPTION_KEY

# Test key manually
python -c "
from cryptography.fernet import Fernet
key = 'YOUR_KEY_HERE'
Fernet(key.encode())
print('Key is valid')
"
```

## Recovery Procedures

### Lost Encryption Key

**Impact**: Cannot decrypt existing user passwords and sessions.

**Recovery Options**:

1. **If you have database backup with matching key**:
   ```bash
   # Restore database
   cp /data/sync.db.backup /data/sync.db

   # Restore key from backup
   # (if backed up separately)
   ```

2. **If no key backup exists**:
   ```bash
   # Generate new key
   python scripts/generate_key.py --env >> .env

   # Clear encrypted data (users must re-authenticate)
   sqlite3 /data/sync.db "UPDATE users SET
     bookwyrm_password_encrypted = NULL,
     bookwyrm_session_encrypted = NULL"

   # Restart service
   docker-compose restart sync-service

   # Notify users to re-authenticate
   ```

### Corrupted Encrypted Data

**Symptoms**: Decryption errors for specific users.

**Recovery**:

```bash
# Identify affected users
docker-compose logs sync-service | grep "decryption failed"

# Clear their encrypted data
sqlite3 /data/sync.db "UPDATE users
  SET bookwyrm_password_encrypted = NULL,
      bookwyrm_session_encrypted = NULL
  WHERE id = 'USER_ID'"

# User must re-authenticate
```

### Key Compromised

**Immediate Actions**:

1. Generate new key: `python scripts/generate_key.py`
2. Update `.env` with new key
3. Add old key to `LEGACY_ENCRYPTION_KEYS`
4. Restart service
5. Force all users to re-authenticate
6. Review access logs
7. Notify security team
8. Document incident

### Database Restore with Wrong Key

**Problem**: Restored old database but have new key.

**Solution**:

```bash
# Find backup of old key (check .env backups)
grep ENCRYPTION_KEY .env.backup*

# Add old key as legacy key
echo "LEGACY_ENCRYPTION_KEYS=old_key" >> .env

# Restart service
docker-compose restart sync-service

# Gradually rotate users to new key
# (automatic on next authentication)
```

## Additional Resources

- [Fernet Specification](https://github.com/fernet/spec/blob/master/Spec.md)
- [Cryptography Library Docs](https://cryptography.io/en/latest/fernet/)
- [OWASP Key Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)

## Support

For key management issues:

1. Check this documentation
2. Review application logs
3. Test key validity with scripts
4. Check GitHub issues
5. Contact security team for key compromise

---

**Last Updated**: 2026-02-10
**Version**: 1.0

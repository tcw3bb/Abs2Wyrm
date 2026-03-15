# Security Policy

## Overview

This document describes the security architecture, known risks, and best practices for deploying and maintaining the Abs2Wyrm sync service.

## Reporting Security Vulnerabilities

If you discover a security vulnerability, please report it via [GitHub Security Advisories](https://github.com/yourusername/Abs2Wyrm/security/advisories/new). Do not open a public GitHub issue.

---

## Authentication & Authorization

### API Key Security

- **Storage**: API keys are hashed with bcrypt (12 rounds) before storage
- **Lookup**: SHA-256 prefix enables O(1) indexed lookup while maintaining security
- **Expiry**: All API keys support expiration dates
- **Scopes**: Role-based access control via scopes (`admin`, `read`, `write`)

### Password Encryption (Reversible)

**⚠️ IMPORTANT ARCHITECTURAL CONSTRAINT**

Audiobookshelf and BookWyrm user passwords are stored using **reversible Fernet encryption** rather than irreversible hashing. This is an architectural requirement: the sync service must replay plaintext credentials to authenticate against both external services.

**Risk**: A compromised `ENCRYPTION_KEY` environment variable reveals all stored user passwords in plaintext.

**Mitigations**:

1. **Store encryption keys in a secrets manager** (e.g., Docker secrets, Vault, AWS Secrets Manager) — never in a `.env` file on disk
2. **Use key rotation**: The `LEGACY_ENCRYPTION_KEYS` environment variable supports rotating keys without downtime
3. **Regular rotation schedule**: Rotate the `ENCRYPTION_KEY` at least quarterly
4. **Access control**: Restrict file system access to the database file and environment files
5. **Audit logging**: All user creation and password updates are logged to the audit log

**Key Management**:

```bash
# Generate a new Fernet key
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Rotate keys (set new key as primary, move old key to LEGACY_ENCRYPTION_KEYS)
ENCRYPTION_KEY=<new_key>
LEGACY_ENCRYPTION_KEYS=<old_key1>,<old_key2>
```

The application will automatically decrypt data with legacy keys and re-encrypt with the current key during normal operations.

---

## Database Security

### SQLite Isolation Risk (Default Deployment)

**⚠️ KNOWN LIMITATION**

When using **SQLite** (the default database), the application relies entirely on **application-level filtering** (`WHERE user_id = ?`) to enforce row-level isolation between users. There is no database-enforced isolation layer.

**Risk**: If a developer adds an API endpoint without proper `user_id` filtering, all users' data could be exposed in SQLite deployments.

**Mitigations**:

1. **Code review**: All new API endpoints must include `require_user_access()` dependency
2. **Database queries**: Filter by both `resource_id` AND `user_id` in all queries
3. **Testing**: Integration tests should verify user isolation for all endpoints
4. **PostgreSQL**: Use PostgreSQL with Row-Level Security (RLS) for production deployments (see below)

**Example (Correct)**:

```python
@router.get("/{mapping_id}")
async def get_mapping(
    user_id: int,
    mapping_id: int,
    authorized_user: User = Depends(require_user_access()),
    session: AsyncSession = Depends(get_db),
):
    # Filter by BOTH user_id and mapping_id
    stmt = select(BookMapping).where(
        BookMapping.id == mapping_id,
        BookMapping.user_id == user_id,  # Critical: always filter by user_id
    )
    result = await session.execute(stmt)
    mapping = result.scalar_one_or_none()
```

### PostgreSQL Row-Level Security (Recommended for Production)

When using PostgreSQL, the application automatically enables Row-Level Security (RLS) policies that enforce user isolation at the database level, even if application code has a bug.

**RLS Tables**:

- `users`
- `book_mappings`
- `sync_states`
- `book_create_requests`
- `api_keys`
- `audit_logs`

**Session Context**:

The application sets `app.current_user_id` for each database session. All RLS policies filter rows using:

```sql
USING (user_id = current_setting('app.current_user_id', true)::integer)
```

This provides defense-in-depth: even if application code fails to filter by `user_id`, PostgreSQL will enforce isolation.

---

## SSRF Protection

The application includes comprehensive Server-Side Request Forgery (SSRF) protection in `src/utils/ssrf_protection.py`:

- Blocks private IP ranges (RFC 1918, loopback, link-local)
- Blocks cloud metadata endpoints (AWS, GCP, Azure, Oracle, DigitalOcean)
- Validates URL schemes (only `http://` and `https://` allowed)
- Performs DNS resolution and validates resolved IPs

All external URLs (ABS server, BookWyrm server, cover URLs) are validated at startup and runtime.

---

## Rate Limiting

Rate limiting is enforced per-user, per-API-key, and per-IP address using SlowAPI:

- **Registration**: 5 requests/hour
- **Authentication**: 30 requests/minute
- **Admin operations**: 30 requests/minute
- **Read operations**: 100 requests/minute
- **Write operations**: 60 requests/minute
- **Approval/reject actions**: 10 requests/minute (prevents HMAC token brute-forcing)

**Known Limitation**: Rate limiting uses in-memory storage by default, which is per-process in multi-worker deployments. For production, configure Redis-backed storage:

```python
# In src/middleware/rate_limit.py
storage_uri=f"redis://{REDIS_HOST}:{REDIS_PORT}"
```

---

## Audit Logging

All security-relevant events are logged to the `audit_logs` database table:

- Authentication attempts (success and failure)
- User creation, updates, deletion
- Permission changes
- Resource access

**Sensitive Data Protection**: The audit logger includes a denylist that rejects any attempt to log passwords, tokens, API keys, or secrets in the `details` field.

**Forbidden Keys**:

```python
FORBIDDEN_DETAIL_KEYS = {
    "password", "token", "key", "secret", "api_key",
    "abs_password", "bookwyrm_password", "encryption_key",
    "session_cookie", "authorization", "bearer"
}
```

If you attempt to log these keys, the application will raise a `ValueError` and refuse to create the audit log entry.

---

## Development Mode (DEV_MODE)

**⚠️ CRITICAL WARNING**

When `DEV_MODE=true`, the application returns **raw exception messages** in HTTP responses, including:

- Database connection strings (may include credentials)
- File paths
- Stack traces
- Partial credentials or tokens

**This setting MUST NEVER be enabled outside of isolated local development.**

On startup, the application logs a prominent warning if DEV_MODE is enabled.

---

## CI/CD Security

See `security-audit-2-19.md` Phase 1 and Phase 2 findings for CI/CD hardening steps, including:

- Pinning GitHub Actions by full commit SHA
- Adding `permissions:` blocks to workflows
- Enabling security scan failure gates
- Hash-pinned dependency verification
- SBOM generation

---

## Request Size Limits

The application enforces a configurable maximum request size (default: 10MB) to prevent memory exhaustion and DoS attacks. The middleware:

1. Checks `Content-Length` header if present
2. Streams and counts actual body bytes if `Content-Length` is missing (prevents chunked encoding bypass)

---

## Security Headers

All responses include security headers via `SecurityHeadersMiddleware`:

- `Strict-Transport-Security`: 1 year with preload
- `X-Content-Type-Options`: nosniff
- `X-Frame-Options`: DENY
- `X-XSS-Protection`: 1; mode=block
- `Content-Security-Policy`: Restrictive policy (allows `'unsafe-inline'` for styles due to Swagger UI requirement)
- `Referrer-Policy`: strict-origin-when-cross-origin
- `Permissions-Policy`: Restrictive (denies geolocation, camera, microphone, payment)

---

## Secrets Management

### Never Commit

The following files are excluded from git and MUST NEVER be committed:

- `.env*`
- `*.db` (SQLite databases)
- `cosign.key`, `*.sig` (signing keys)
- `credentials.json`

### Environment Variables

All sensitive configuration is loaded from environment variables:

- `ENCRYPTION_KEY` (Fernet key for password encryption)
- `LEGACY_ENCRYPTION_KEYS` (comma-separated legacy keys for rotation)
- `DATABASE_URL` (if using PostgreSQL)
- `NTFY_TOKEN` (for alert notifications)

### Docker Secrets

For production deployments, use Docker secrets or a secrets manager:

```yaml
# docker-compose.yml
services:
  sync-service:
    secrets:
      - encryption_key
    environment:
      ENCRYPTION_KEY_FILE: /run/secrets/encryption_key

secrets:
  encryption_key:
    external: true
```

---

## Security Best Practices

1. **Use PostgreSQL with RLS in production** (not SQLite)
2. **Store encryption keys in a secrets manager** (not `.env` files)
3. **Rotate encryption keys quarterly** using `LEGACY_ENCRYPTION_KEYS`
4. **Disable OpenAPI docs in production** (`docs_url=None` when not in dev mode)
5. **Configure Redis for rate limiting** in multi-worker deployments
6. **Review audit logs regularly** for suspicious activity
7. **Run security scans** (Trivy, pip-audit, bandit) in CI/CD
8. **Never enable `DEV_MODE` outside local development**
9. **Apply all Phase 1 and Phase 2 security fixes** from the security audit

---

## Known Accepted Risks

| Risk | Severity | Mitigation Strategy |
|------|----------|---------------------|
| Reversible password encryption | High | Key rotation, secrets manager, access control, audit logging |
| SQLite lacks RLS enforcement | Medium | Code review, testing, use PostgreSQL in production |
| In-memory rate limiting (per-process) | Low | Configure Redis for production deployments |
| CSP allows `'unsafe-inline'` for styles | Low | Required for Swagger UI; disable docs in production |

---

## Contact

For security concerns or questions, contact the repository maintainers.

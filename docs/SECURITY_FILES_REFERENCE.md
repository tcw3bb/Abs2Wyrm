# Security Implementation Files Reference

## Quick Reference for Security Components

### Utility Functions

#### Path Validation
```python
from src.utils.path_validator import validate_database_path, validate_log_path

# Validate database path
db_path = validate_database_path("./data/sync.db")

# Validate log path
log_path = validate_log_path("./data/logs/app.log")
```

#### SSRF Protection
```python
from src.utils.ssrf_protection import validate_url, validate_url_safe

# Validate URL (raises exception on failure)
validate_url("https://example.com")

# Safe validation (returns tuple)
is_valid, error = validate_url_safe("http://192.168.1.1")
```

#### Log Sanitization
```python
from src.utils.log_sanitizer import sanitize_log_message, sanitize_dict, sanitize_url

# Sanitize log message
safe_message = sanitize_log_message("password=secret123")

# Sanitize dictionary
safe_dict = sanitize_dict({"api_key": "abc123", "data": "value"})

# Sanitize URL
safe_url = sanitize_url("https://user:pass@example.com?token=abc")
```

#### Security Utilities
```python
from src.utils.security_utils import (
    generate_secure_token,
    generate_csrf_token,
    validate_csrf_token,
    timing_safe_compare,
    generate_api_key,
    generate_csp_header,
)

# Generate tokens
token = generate_secure_token()
csrf = generate_csrf_token()
api_key = generate_api_key(prefix="abs")

# Validate CSRF
is_valid = validate_csrf_token(user_token, expected_token)

# Timing-safe comparison
matches = timing_safe_compare(secret1, secret2)

# Generate CSP header
csp = generate_csp_header(script_src="'self' 'unsafe-inline'")
```

#### Audit Logging
```python
from src.utils.audit_logger import (
    log_audit_event,
    log_authentication_attempt,
    log_user_creation,
    log_data_access,
)

# Log authentication
await log_authentication_attempt(
    db=session,
    username="alice",
    success=True,
    ip_address="192.168.1.100",
    user_id=42
)

# Log user creation
await log_user_creation(
    db=session,
    user_id=42,
    username="alice",
    created_by_user_id=1
)

# Log data access
await log_data_access(
    db=session,
    resource_type="book_mapping",
    resource_id=123,
    user_id=42,
    action="read"
)
```

#### Config Validation
```python
from src.utils.config_validator import validate_config, validate_and_log_errors

# Get list of errors
errors = validate_config(settings)

# Validate and log (fails on critical errors)
validate_and_log_errors(settings, fail_on_error=True)
```

### Database Components

#### RLS Policies
```python
from src.database.rls_policies import (
    get_enable_rls_sql,
    get_create_policy_sql,
    is_rls_supported,
)

# Check if database supports RLS
if is_rls_supported(database_url):
    # Get SQL statements
    enable_statements = get_enable_rls_sql()
    policy_statements = get_create_policy_sql()
```

#### RLS Session Context
```python
from src.database.session import set_rls_user_context, get_db_with_user_context

# Manual context setting
async with get_db() as session:
    await set_rls_user_context(session, user_id=42)
    # Queries now filtered by user_id

# Automatic context
async with get_db_with_user_context(user_id=42) as session:
    # Queries automatically filtered
    mappings = await session.query(BookMapping).all()
```

### Metrics

#### Prometheus Metrics
```python
from src.middleware.metrics import (
    record_security_event,
    record_auth_attempt,
    record_ssrf_blocked,
    record_audit_log,
)

# Record security event
record_security_event("ssrf_blocked", severity="high")

# Record auth attempt
record_auth_attempt(success=True, method="password")

# Record SSRF block
record_ssrf_blocked("private_ip")

# Record audit log
record_audit_log("user.login", "user", "success")
```

### Migrations

#### Run Migrations
```bash
# Enable RLS policies (PostgreSQL only)
python -m src.database.migrations.003_enable_rls

# Create audit logs table
python -m src.database.migrations.004_create_audit_logs
```

### Testing

#### Run Tests
```bash
# Run security control tests
pytest tests/unit/test_security_controls.py -v

# Run audit logging integration tests
pytest tests/integration/test_audit_logging.py -v

# Run all security tests with coverage
pytest tests/unit/test_security_controls.py tests/integration/test_audit_logging.py --cov=src/utils --cov=src/database --cov-report=html
```

### File Locations

#### Utilities
- `src/utils/path_validator.py` - Path validation
- `src/utils/ssrf_protection.py` - SSRF protection
- `src/utils/log_sanitizer.py` - Log sanitization
- `src/utils/sanitizing_handler.py` - Sanitizing log handler
- `src/utils/audit_logger.py` - Audit logging
- `src/utils/config_validator.py` - Config validation
- `src/utils/security_utils.py` - Security utilities

#### Database
- `src/database/models.py` - AuditLog model
- `src/database/rls_policies.py` - RLS policy definitions
- `src/database/session.py` - RLS session context
- `src/database/migrations/003_enable_rls.py` - RLS migration
- `src/database/migrations/004_create_audit_logs.py` - Audit log migration

#### Middleware
- `src/middleware/metrics.py` - Prometheus metrics

#### Tests
- `tests/unit/test_security_controls.py` - Unit tests (35 tests)
- `tests/integration/test_audit_logging.py` - Integration tests (11 tests)

### Common Patterns

#### Validate User Input Path
```python
from src.utils.path_validator import validate_database_path, PathValidationError

try:
    safe_path = validate_database_path(user_provided_path)
    # Use safe_path
except PathValidationError as e:
    return {"error": f"Invalid path: {e}"}
```

#### Validate External URL
```python
from src.utils.ssrf_protection import validate_url, SSRFProtectionError

try:
    validate_url(user_provided_url)
    # Safe to make request
except SSRFProtectionError as e:
    logger.warning(f"SSRF attempt blocked: {e}")
    return {"error": "Invalid URL"}
```

#### Sanitize Logs Automatically
Logs are automatically sanitized when using the logger:

```python
import logging

logger = logging.getLogger(__name__)

# This will automatically be sanitized
logger.info(f"User logged in: password={password}")
# Output: "User logged in: password=**REDACTED**"
```

#### Audit Critical Actions
```python
from src.utils.audit_logger import log_audit_event

async def delete_user(user_id: int, current_user: User):
    # Perform deletion
    await db.delete(user)
    await db.commit()

    # Audit the action
    await log_audit_event(
        db=db,
        action="user.deleted",
        resource_type="user",
        resource_id=user_id,
        user_id=current_user.id,
        ip_address=request.client.host,
        status="success"
    )
```

#### Generate Secure Tokens
```python
from src.utils.security_utils import generate_secure_token, generate_api_key

# Session token
session_token = generate_secure_token(length=32)

# API key
api_key = generate_api_key(prefix="abs", length=32)

# CSRF token
csrf_token = generate_csrf_token()
```

### Configuration

#### Environment Variables
```bash
# Required
ENCRYPTION_KEY=<fernet-key>  # Generate with: python scripts/generate_key.py
DATABASE_URL=sqlite+aiosqlite:///data/sync.db
ABS_URL=http://audiobookshelf:8080
BOOKWYRM_DOMAIN=bookwyrm.example.com

# Optional Security Settings
SESSION_TIMEOUT_HOURS=24
CORS_ALLOWED_ORIGINS=http://localhost:3000,https://app.example.com
RATE_LIMIT_ENABLED=true
SECURITY_HEADERS_ENABLED=true
ENABLE_METRICS=true
```

### Troubleshooting

#### RLS Not Working
- Check if using PostgreSQL (RLS not supported on SQLite)
- Verify migration 003 ran successfully
- Check `app.current_user_id` is set in session
- Use `get_db_with_user_context()` for automatic context

#### Logs Still Showing Sensitive Data
- Verify sanitizing handler is installed (check logger.py)
- Check if using custom log handlers (need to wrap them)
- Test sanitization: `sanitize_log_message("password=test")`

#### SSRF Protection Too Strict
- Use `allow_private=True` for internal networks
- Use `allow_localhost=True` for local development
- Example: `validate_url(url, allow_localhost=True)`

#### Audit Logs Not Recording
- Check database migration 004 ran successfully
- Verify `audit_logs` table exists
- Check for errors in application logs
- Audit logging failures are logged but don't break requests

#### Config Validation Failing
- Check ENCRYPTION_KEY is valid Fernet key
- Verify DATABASE_URL path is in allowed directory
- Check CORS_ALLOWED_ORIGINS doesn't contain '*'
- Review startup logs for detailed error messages

---

For more details, see: `SECURITY_IMPLEMENTATION_SUMMARY.md`

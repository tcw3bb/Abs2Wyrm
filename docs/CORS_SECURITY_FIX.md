# CORS Security Fix Summary

## Overview
Fixed critical CORS misconfiguration that allowed all origins (`allow_origins=["*"]`) with credentials enabled, which could enable CSRF attacks and credential theft.

## Changes Made

### 1. Added CORS Configuration to `src/config.py` (lines 222-231)

Added two new configuration fields to the `Settings` class:

```python
# CORS Configuration
cors_allowed_origins: str = Field(
    default="http://localhost:3000,http://localhost:8080",
    description="Comma-separated list of allowed CORS origins (no wildcards)",
)

cors_allow_credentials: bool = Field(
    default=True,
    description="Allow credentials in CORS requests",
)
```

### 2. Added CORS Validator to `src/config.py` (lines 329-351)

Added a field validator that:
- Rejects wildcard origins (`"*"`)
- Validates that all origins start with `http://` or `https://`
- Provides clear error messages for security violations

```python
@field_validator("cors_allowed_origins")
@classmethod
def validate_cors_origins(cls, v: str) -> str:
    """Validate CORS origins - reject wildcards for security."""
    if not v:
        raise ValueError("CORS_ALLOWED_ORIGINS cannot be empty")

    origins = [origin.strip() for origin in v.split(",")]

    # Reject wildcard origins when credentials are enabled
    for origin in origins:
        if origin == "*":
            raise ValueError(
                "CORS wildcard origin '*' is not allowed with credentials enabled. "
                "Specify explicit origins (e.g., 'http://localhost:3000,https://app.example.com')"
            )
        # Validate origin format
        if not origin.startswith(("http://", "https://")):
            raise ValueError(
                f"Invalid CORS origin '{origin}': must start with http:// or https://"
            )

    return v
```

### 3. Updated CORS Middleware in `src/main.py` (lines 163-177)

**BEFORE (INSECURE):**
```python
# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ❌ CRITICAL: Allows any website
    allow_credentials=True,  # ❌ CRITICAL: With credentials!
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**AFTER (SECURE):**
```python
# CORS middleware - Load settings at app startup
from .config import get_settings

settings = get_settings()

# Parse allowed origins from configuration
allowed_origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,  # ✅ Specific origins only, no wildcards
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
)
```

### 4. Environment Configuration Required

**Add to `.env.example`:**
```bash
# CORS Configuration
# Comma-separated list of allowed origins (NO wildcards allowed)
# Examples:
#   Development: http://localhost:3000,http://localhost:8080
#   Production: https://app.example.com,https://admin.example.com
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8080
CORS_ALLOW_CREDENTIALS=true
```

**Add to `.env`:**
```bash
# Development
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8080

# Production (example)
# CORS_ALLOWED_ORIGINS=https://app.example.com,https://admin.example.com
```

## Security Improvements

### Before Fix
- **Risk:** Any website could make authenticated requests to the API
- **Attack Vector:** CSRF, session hijacking, credential theft
- **OWASP:** A01:2025 Broken Access Control, A05:2025 Security Misconfiguration
- **CWE:** CWE-942 (Permissive Cross-domain Policy)

### After Fix
- **Protection:** Only explicitly allowed origins can make requests
- **Validation:** Wildcard origins rejected at configuration load time
- **Specificity:** Explicit HTTP methods and headers (principle of least privilege)
- **Flexibility:** Configurable per environment via environment variables

## Verification

### 1. Test Wildcard Rejection
```bash
# This should FAIL to start the app
export CORS_ALLOWED_ORIGINS="*"
python -m uvicorn src.main:app

# Expected error:
# ValueError: CORS wildcard origin '*' is not allowed with credentials enabled.
```

### 2. Test Invalid Origin Format
```bash
# This should FAIL to start the app
export CORS_ALLOWED_ORIGINS="example.com"
python -m uvicorn src.main:app

# Expected error:
# ValueError: Invalid CORS origin 'example.com': must start with http:// or https://
```

### 3. Test Valid Configuration
```bash
# This should START successfully
export CORS_ALLOWED_ORIGINS="http://localhost:3000,http://localhost:8080"
python -m uvicorn src.main:app

# App should start without errors
```

### 4. Test CORS Rejection with curl

**Test Unauthorized Origin (should be rejected):**
```bash
curl -H "Origin: http://evil.com" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     http://localhost:8000/api/health/status \
     -v 2>&1 | grep -i "access-control"

# Should NOT include "access-control-allow-origin: http://evil.com"
```

**Test Authorized Origin (should be allowed):**
```bash
curl -H "Origin: http://localhost:3000" \
     -H "Access-Control-Request-Method: GET" \
     -X OPTIONS \
     http://localhost:8000/api/health/status \
     -v 2>&1 | grep -i "access-control"

# Should include "access-control-allow-origin: http://localhost:3000"
```

## Migration Guide

### For Development
1. Update `.env`:
   ```bash
   echo "CORS_ALLOWED_ORIGINS=http://localhost:3000,http://localhost:8080" >> .env
   ```

2. Restart the service:
   ```bash
   docker-compose down
   docker-compose up -d
   ```

### For Production
1. Update environment configuration:
   ```bash
   # Example for production deployment
   CORS_ALLOWED_ORIGINS=https://app.example.com,https://admin.example.com
   ```

2. Verify origins match your frontend URLs exactly (including protocol and port)

3. Test CORS before deploying to production:
   ```bash
   # From your frontend domain
   curl -H "Origin: https://app.example.com" \
        -H "Access-Control-Request-Method: GET" \
        -X OPTIONS \
        https://api.example.com/api/health/status
   ```

## Default Behavior

If `CORS_ALLOWED_ORIGINS` is not set in the environment:
- **Default:** `http://localhost:3000,http://localhost:8080`
- **Safe for:** Local development
- **Not suitable for:** Production (must configure explicit production origins)

## Breaking Changes

**None** - The default configuration maintains development functionality while rejecting production wildcards.

## Related Issues

- Fixes security audit issue #2: "Permissive CORS Configuration with Credentials"
- OWASP A01:2025 - Broken Access Control
- OWASP A05:2025 - Security Misconfiguration
- CWE-942 - Permissive Cross-domain Policy

## Testing

All existing tests should continue to pass. No test modifications required since:
1. Default values are suitable for testing (localhost origins)
2. Tests don't make cross-origin requests
3. Configuration is loaded from environment (tests can override if needed)

To test CORS validation:
```python
import pytest
from pydantic import ValidationError
from src.config import Settings

def test_cors_rejects_wildcard():
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            abs_url="http://test:8080",
            bookwyrm_domain="test.com",
            encryption_key="valid-key-here",
            cors_allowed_origins="*"
        )
    assert "wildcard origin" in str(exc_info.value).lower()

def test_cors_requires_protocol():
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            abs_url="http://test:8080",
            bookwyrm_domain="test.com",
            encryption_key="valid-key-here",
            cors_allowed_origins="example.com"
        )
    assert "must start with http" in str(exc_info.value).lower()

def test_cors_accepts_valid_origins():
    settings = Settings(
        abs_url="http://test:8080",
        bookwyrm_domain="test.com",
        encryption_key="valid-key-here",
        cors_allowed_origins="http://localhost:3000,https://app.example.com"
    )
    assert settings.cors_allowed_origins == "http://localhost:3000,https://app.example.com"
```

## Documentation Updates Needed

- [ ] Update `.env.example` with CORS configuration section
- [ ] Update deployment documentation with CORS configuration requirements
- [ ] Add CORS troubleshooting guide to README or docs

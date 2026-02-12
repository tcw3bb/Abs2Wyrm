# Error Handling and Information Disclosure Prevention

## Overview

The application implements robust error handling with automatic sanitization to prevent information disclosure vulnerabilities. Error messages are sanitized based on the `DEV_MODE` environment variable.

## Security Principles

1. **Defense in Depth**: Multiple layers of protection
   - Server-side logging of full error details
   - Client-side sanitization based on environment
   - Path redaction in validation errors
   - Context filtering for sensitive data

2. **Development vs Production**:
   - **Production** (`DEV_MODE=false` or not set): Generic error messages
   - **Development** (`DEV_MODE=true`): Detailed error messages for debugging

## Implementation

### Error Sanitization Module

**File**: `/home/twebb/code/audiobook-storygraph/src/utils/error_formatter.py`

#### Functions

##### `sanitize_error_message(exc, request_path, request_method, request_id)`

Sanitizes exception messages for client responses while logging full details server-side.

**Production Mode** (`DEV_MODE=false`):
```json
{
  "error": "Internal server error",
  "message": "An unexpected error occurred",
  "path": "/api/users",
  "request_id": "abc123"
}
```

**Development Mode** (`DEV_MODE=true`):
```json
{
  "error": "Internal server error",
  "message": "Database connection failed: Connection to 192.168.1.100:5432 timed out",
  "exception_type": "ValueError",
  "path": "/api/users",
  "request_id": "abc123"
}
```

##### `sanitize_validation_errors(errors)`

Sanitizes Pydantic validation errors by removing file paths and filtering sensitive context.

**Before Sanitization**:
```json
{
  "loc": ["body", "email"],
  "msg": "Error in /home/user/audiobook-storygraph/src/models/user.py: Invalid email",
  "type": "value_error.email",
  "ctx": {
    "error": "ValueError: Invalid format",
    "reason": "Must contain @",
    "class_name": "EmailValidator"
  }
}
```

**After Sanitization** (Production):
```json
{
  "loc": ["body", "email"],
  "msg": "Error in [internal path]: Invalid email",
  "type": "value_error.email"
}
```

### Exception Handlers

**File**: `/home/twebb/code/audiobook-storygraph/src/main.py`

#### Global Exception Handler

Catches all unhandled exceptions and returns sanitized responses.

**Lines**: 232-261

**Key Features**:
- Extracts request ID from headers
- Calls `sanitize_error_message()` for sanitization
- Always returns HTTP 500 status
- Preserves all logging server-side

#### Validation Exception Handler

Handles Pydantic validation errors from request data.

**Lines**: 264-296

**Key Features**:
- Logs full validation errors server-side
- Calls `sanitize_validation_errors()` for sanitization
- Returns HTTP 422 status
- Preserves validation structure for client debugging

## Configuration

### Environment Variables

```bash
# Enable development mode (detailed errors)
DEV_MODE=true

# Disable development mode (generic errors) - DEFAULT
DEV_MODE=false
```

### Settings File

The `dev_mode` setting is also available in `/home/twebb/code/audiobook-storygraph/src/config.py`:

```python
dev_mode: bool = Field(
    default=False,
    description="Enable development mode with hot reload",
)
```

**Note**: The error formatter uses the `DEV_MODE` environment variable directly to avoid circular dependencies with the Settings object.

## Testing

### Unit Tests

**File**: `/home/twebb/code/audiobook-storygraph/tests/unit/test_error_formatter.py`

Tests cover:
- Production mode returns generic messages
- Development mode returns detailed messages
- File paths are removed from validation errors
- Sensitive context is filtered in production
- Original error structure is preserved
- Empty context is removed after filtering

### Manual Testing

**File**: `/home/twebb/code/audiobook-storygraph/tests/manual/test_error_sanitization.py`

Run the manual test to see the difference:

```bash
# Production mode
python tests/manual/test_error_sanitization.py

# Development mode
DEV_MODE=true python tests/manual/test_error_sanitization.py
```

### Integration Tests

**File**: `/home/twebb/code/audiobook-storygraph/tests/integration/test_error_handling.py`

Tests the full error handling flow with FastAPI endpoints.

## Best Practices

### For Developers

1. **Always use DEV_MODE=true during development**:
   ```bash
   export DEV_MODE=true
   uvicorn src.main:app --reload
   ```

2. **Never use DEV_MODE=true in production**:
   ```bash
   # Production deployment
   export DEV_MODE=false  # or omit entirely
   uvicorn src.main:app --workers 4
   ```

3. **Check logs for full error details**:
   - All exceptions are logged with full stack traces
   - Use request_id to correlate errors
   - Log files contain sensitive information - protect them

4. **Add custom exceptions for better error handling**:
   ```python
   class DatabaseConnectionError(Exception):
       """Raised when database connection fails."""
       pass
   ```

### For Operators

1. **Protect log files**:
   - Set appropriate file permissions (600 or 640)
   - Rotate logs regularly
   - Use log aggregation with access controls

2. **Monitor error rates**:
   - Track HTTP 500 errors
   - Alert on error rate spikes
   - Review error logs regularly

3. **Environment separation**:
   - Development: DEV_MODE=true
   - Staging: DEV_MODE=false
   - Production: DEV_MODE=false (always)

## Information Disclosure Vulnerabilities

### What We Prevent

1. **Internal file paths**:
   - ❌ `/home/user/audiobook-storygraph/src/models/user.py`
   - ✅ `[internal path]`

2. **Sensitive configuration**:
   - ❌ `Database connection failed: Connection to 192.168.1.100:5432`
   - ✅ `An unexpected error occurred`

3. **Stack traces**:
   - ❌ Full Python traceback in response
   - ✅ Full traceback in server logs only

4. **Internal class names**:
   - ❌ `ctx: {"class_name": "PasswordValidator"}`
   - ✅ Context filtered in production

### What We Log

**Always logged server-side** (regardless of DEV_MODE):
- Full exception message
- Complete stack trace
- Request path and method
- Request ID for correlation
- Exception type and context

## Examples

### Example 1: Database Connection Error

**Exception**:
```python
raise ValueError("Connection to database 192.168.1.100:5432 failed: timeout")
```

**Production Response**:
```json
{
  "error": "Internal server error",
  "message": "An unexpected error occurred",
  "path": "/api/users",
  "request_id": "abc-123"
}
```

**Server Log**:
```
ERROR: Unhandled exception in POST /api/users: Connection to database 192.168.1.100:5432 failed: timeout
Traceback (most recent call last):
  ...
ValueError: Connection to database 192.168.1.100:5432 failed: timeout
```

### Example 2: Validation Error

**Invalid Request**:
```json
{
  "email": "not-an-email",
  "age": -5
}
```

**Production Response**:
```json
{
  "error": "Validation error",
  "details": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    },
    {
      "loc": ["body", "age"],
      "msg": "ensure this value is greater than 0",
      "type": "value_error.number.not_gt"
    }
  ],
  "path": "/api/users"
}
```

## Related Security Measures

This error handling complements other security measures:

1. **Input validation** (Pydantic schemas)
2. **Authentication** (session management)
3. **CORS configuration** (explicit origins)
4. **Rate limiting** (prevent abuse)
5. **Encryption** (sensitive data at rest)

## References

- OWASP: [Error Handling](https://owasp.org/www-community/Improper_Error_Handling)
- OWASP: [Information Leakage](https://owasp.org/www-community/Improper_Error_Handling)
- FastAPI: [Exception Handlers](https://fastapi.tiangolo.com/tutorial/handling-errors/)

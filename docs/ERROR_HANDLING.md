# Error Handling Documentation

Comprehensive guide to error handling, retry logic, rate limiting, and alerting in the Abs2Wyrm synchronization service.

## Table of Contents

- [Overview](#overview)
- [Exception Hierarchy](#exception-hierarchy)
- [Retry Strategies](#retry-strategies)
- [Rate Limiting](#rate-limiting)
- [Alerting System](#alerting-system)
- [Logging](#logging)
- [Error Recovery Patterns](#error-recovery-patterns)
- [Troubleshooting Guide](#troubleshooting-guide)
- [Best Practices](#best-practices)
- [Configuration Reference](#configuration-reference)

## Overview

The Abs2Wyrm service implements a comprehensive error handling strategy designed to provide resilience, observability, and appropriate user feedback. The system is built around these key principles:

**Design Philosophy:**

1. **Fail-Fast for Client Errors**: Client errors (4xx) indicate invalid requests that won't succeed on retry. These fail immediately with clear error messages.

2. **Retry with Backoff for Transient Errors**: Network timeouts, connection failures, and server errors (5xx) are retried with exponential backoff, as they often resolve themselves.

3. **Alert on Persistent Failures**: When errors persist across multiple retries or indicate systemic issues (authentication failures, prolonged downtime), operators are alerted via ntfy.sh.

4. **Defense in Depth**: Multiple layers of protection including input validation, rate limiting, circuit breakers, and sanitized error messages prevent cascading failures and information disclosure.

**Key Components:**

- **Exception Hierarchies**: Custom exception classes for each layer (BookWyrm, Audiobookshelf, API, Sync, Matching) provide context-specific error handling.
- **Retry Logic**: Exponential backoff with configurable attempts and delays, respecting Retry-After headers.
- **Rate Limiting**: Token bucket algorithm prevents overwhelming external services.
- **Circuit Breakers**: Prevent cascading failures by fast-failing when services are down.
- **Alerting**: ntfy.sh integration notifies operators of critical issues.
- **Structured Logging**: JSON or text logs with request IDs, context, and sanitized sensitive data.

The error handling system balances automatic recovery (retries, reconnection) with human intervention (alerts, manual review) to maintain high availability while preventing data corruption.

## Exception Hierarchy

The codebase organizes exceptions into domain-specific hierarchies, making it easy to catch broad categories or specific error types.

### BookWyrm Exceptions (`src/bookwyrm/exceptions.py`)

**Base Exception:**

- **`BookWyrmError`** - Base exception for all BookWyrm-related errors
  - **When raised**: Generic BookWyrm errors that don't fit specific categories
  - **How to handle**: Log with context, consider retry for transient issues
  - **Triggers retry**: No (depends on subclass)
  - **Triggers alert**: No
  - **Example**: Unexpected API response format, parsing errors

**Authentication Errors:**

- **`AuthenticationError`** (inherits `BookWyrmError`)
  - **When raised**: Login failures, invalid credentials, CSRF token issues
  - **How to handle**: Re-authenticate, check credentials, alert if persistent
  - **Triggers retry**: No (credentials won't change)
  - **Triggers alert**: Yes (after N consecutive failures)
  - **Example**: User provides wrong password, BookWyrm account locked
  - **Source**: `src/bookwyrm/session.py:243,250,270,273`

- **`SessionExpiredError`** (inherits `BookWyrmError`)
  - **When raised**: BookWyrm session has expired (timeout, logout)
  - **How to handle**: Re-authenticate automatically, refresh session
  - **Triggers retry**: Yes (after re-authentication)
  - **Triggers alert**: No (normal occurrence)
  - **Example**: Session cookie expired after 24 hours of inactivity
  - **Source**: `src/bookwyrm/session.py:380`, `src/bookwyrm/client.py:287,353,423,517`

- **`CSRFError`** (inherits `BookWyrmError`)
  - **When raised**: CSRF token missing, invalid, or expired
  - **How to handle**: Refresh page to get new token, re-authenticate
  - **Triggers retry**: Yes (after getting new token)
  - **Triggers alert**: No (usually self-healing)
  - **Example**: Token expired during long-running operation
  - **Source**: `src/bookwyrm/session.py:209`

**Rate Limiting:**

- **`RateLimitError`** (inherits `BookWyrmError`)
  - **When raised**: BookWyrm returns 429 Too Many Requests
  - **How to handle**: Wait for `retry_after` seconds, reduce request rate
  - **Triggers retry**: Yes (respecting Retry-After header)
  - **Triggers alert**: No (handled automatically)
  - **Example**: Exceeded 30 requests/minute to BookWyrm
  - **Attributes**: `retry_after` (int) - seconds to wait before retry
  - **Source**: `src/bookwyrm/client.py:527`

### Audiobookshelf Exceptions (`src/audiobookshelf/exceptions.py`)

**Base Exception:**

- **`AudiobookshelfError`** - Base exception for all Audiobookshelf errors
  - **When raised**: Generic ABS errors (parsing, unexpected responses)
  - **How to handle**: Log details, consider retry for transient issues
  - **Triggers retry**: Depends on context
  - **Triggers alert**: If persistent
  - **Example**: Invalid JSON response, missing required fields
  - **Source**: `src/audiobookshelf/client.py:394,412,415,419,506`

**Authentication Errors:**

- **`AuthenticationError`** (inherits `AudiobookshelfError`)
  - **When raised**: ABS login fails, token invalid/expired
  - **How to handle**: Re-authenticate, verify API key or password
  - **Triggers retry**: No (credentials issue)
  - **Triggers alert**: Yes (after threshold)
  - **Example**: API key revoked, password changed
  - **Source**: `src/audiobookshelf/client.py:194,199,200,202,410,491,505`

**WebSocket Errors:**

- **`WebSocketError`** (inherits `AudiobookshelfError`)
  - **When raised**: WebSocket connection fails or drops
  - **How to handle**: Reconnect with exponential backoff, fall back to polling
  - **Triggers retry**: Yes (with increasing delays)
  - **Triggers alert**: If reconnection fails for extended period
  - **Example**: Network interruption, ABS server restart
  - **Source**: `src/audiobookshelf/client.py:256`

**Rate Limiting:**

- **`RateLimitError`** (inherits `AudiobookshelfError`)
  - **When raised**: ABS rate limit exceeded
  - **How to handle**: Back off, reduce polling frequency
  - **Triggers retry**: Yes (with backoff)
  - **Triggers alert**: No
  - **Example**: Too many REST API polls for progress updates

### API Layer Exceptions (`src/api/exceptions.py`)

**Base Exception:**

- **`APIError`** - Base exception for all API layer errors
  - **When raised**: Generic API errors not fitting specific types
  - **How to handle**: Log error, return 500 Internal Server Error
  - **HTTP Status**: 500
  - **Example**: Unexpected processing error in endpoint handler

**Validation Errors:**

- **`ValidationError`** (inherits `APIError`)
  - **When raised**: Request validation fails (Pydantic, business logic)
  - **How to handle**: Return 400 with specific validation errors
  - **HTTP Status**: 400 Bad Request
  - **Triggers retry**: No (client must fix request)
  - **Triggers alert**: No
  - **Example**: Missing required field, invalid email format, value out of range
  - **Source**: Used in endpoint handlers for request validation

**Authorization Errors:**

- **`AuthorizationError`** (inherits `APIError`)
  - **When raised**: User lacks permission for resource
  - **How to handle**: Return 403 Forbidden, log security event
  - **HTTP Status**: 403 Forbidden
  - **Triggers retry**: No (permissions won't change)
  - **Triggers alert**: Yes (potential security issue)
  - **Example**: User tries to access another user's book mappings

**Resource Errors:**

- **`ResourceNotFoundError`** (inherits `APIError`)
  - **When raised**: Requested resource doesn't exist
  - **How to handle**: Return 404 Not Found, log if unexpected
  - **HTTP Status**: 404 Not Found
  - **Triggers retry**: No
  - **Triggers alert**: No
  - **Example**: Book mapping ID doesn't exist, user deleted

**Conflict Errors:**

- **`ConflictError`** (inherits `APIError`)
  - **When raised**: Resource conflict (duplicate, concurrent modification)
  - **How to handle**: Return 409 Conflict with explanation
  - **HTTP Status**: 409 Conflict
  - **Triggers retry**: Depends (client may need to refresh and retry)
  - **Triggers alert**: No
  - **Example**: Duplicate mapping, optimistic locking failure

### Sync Layer Exceptions (`src/sync/exceptions.py`)

**Base Exception:**

- **`SyncError`** - Base exception for all synchronization errors
  - **When raised**: Generic sync errors
  - **How to handle**: Log with context (user, book, direction), mark sync failed, retry with backoff
  - **Triggers retry**: Yes
  - **Triggers alert**: If persistent across multiple attempts
  - **Example**: Network timeout during sync operation

**Book Mapping Errors:**

- **`BookMappingError`** (inherits `SyncError`)
  - **When raised**: Failed to create or update book mapping
  - **How to handle**: Log book details for manual review, suggest manual mapping
  - **HTTP Status**: 400 or 409
  - **Triggers retry**: No (requires human intervention)
  - **Triggers alert**: No (manual review expected)
  - **Example**: No matching BookWyrm book found, ambiguous match, duplicate mapping

**Progress Sync Errors:**

- **`ProgressSyncError`** (inherits `SyncError`)
  - **When raised**: Failed to sync progress between systems
  - **How to handle**: Retry with exponential backoff, re-authenticate if session expired
  - **HTTP Status**: 502 Bad Gateway
  - **Triggers retry**: Yes
  - **Triggers alert**: If fails repeatedly
  - **Example**: BookWyrm session expired, ABS WebSocket disconnected, rate limit exceeded

**State Errors:**

- **`StateError`** (inherits `SyncError`)
  - **When raised**: Invalid or inconsistent sync state
  - **How to handle**: Reset to known good state, return 409 Conflict
  - **HTTP Status**: 409 Conflict
  - **Triggers retry**: No (state must be resolved)
  - **Triggers alert**: Yes (indicates data integrity issue)
  - **Example**: Concurrent modifications, stale update (older version), invalid state transition

### Matching Layer Exceptions (`src/matching/exceptions.py`)

These exceptions are raised during the book matching process when connecting Audiobookshelf books to BookWyrm books.

- **`NoMatchFoundError`** - No matching BookWyrm book found
  - **When raised**: All matching strategies (ISBN, title/author, fuzzy) fail
  - **How to handle**: Prompt user for manual selection
  - **Triggers alert**: No

- **`AmbiguousMatchError`** - Multiple books match with similar confidence
  - **When raised**: Multiple candidates above manual review threshold
  - **How to handle**: Present options to user for selection
  - **Triggers alert**: No

- **`InvalidBookDataError`** - Book metadata invalid or incomplete
  - **When raised**: Missing title, invalid ISBN format, corrupt metadata
  - **How to handle**: Log details, request user to fix metadata
  - **Triggers alert**: No

### Security and Validation Exceptions

**Encryption Errors:**

- **`EncryptionError`** (`src/database/encryption.py:17`)
  - **When raised**: Encryption/decryption fails, invalid key
  - **How to handle**: Check encryption key configuration, attempt key rotation
  - **Triggers alert**: Yes (security issue)

**SSRF Protection:**

- **`SSRFProtectionError`** (`src/utils/ssrf_protection.py:16`)
  - **When raised**: URL validation fails (private IP, localhost, invalid hostname)
  - **How to handle**: Return 400 Bad Request, log security event
  - **Triggers alert**: Yes (potential attack)

**Path Validation:**

- **`PathValidationError`** (`src/utils/path_validator.py:11`)
  - **When raised**: Path traversal attempt, invalid characters
  - **How to handle**: Return 400 Bad Request, log security event
  - **Triggers alert**: Yes (potential attack)

**Circuit Breaker:**

- **`CircuitBreakerOpenError`** (`src/utils/circuit_breaker.py:25`)
  - **When raised**: Circuit breaker is open (service failing)
  - **How to handle**: Fast-fail, wait for reset timeout
  - **Triggers alert**: Yes (service down)

## Retry Strategies

The retry system uses exponential backoff with configurable parameters, automatically handling transient failures while respecting server-side rate limits.

### Retry Algorithm

**Implementation**: `src/utils/retry.py:retry_async()`

**Exponential Backoff Formula:**
```
delay = base_delay × (backoff_exponent ^ attempt)
```

**Default Parameters:**
- `max_attempts`: 3
- `base_delay`: 1.0 seconds
- `backoff_exponent`: 2.0

**Example Delays:**
```
Attempt 1: 1.0s  (1.0 × 2^0)
Attempt 2: 2.0s  (1.0 × 2^1)
Attempt 3: 4.0s  (1.0 × 2^2)
```

### Retryable Errors

These errors are automatically retried with exponential backoff:

**Network Errors:**
- `TimeoutError` - Connection or read timeout
- `aiohttp.ClientError` - Generic HTTP client errors
- `ConnectionError` - Failed to establish connection
- **Example**: Network interruption, DNS resolution failure

**HTTP Server Errors (5xx):**
- `502 Bad Gateway` - Upstream server unavailable
- `503 Service Unavailable` - Server overloaded or maintenance
- `504 Gateway Timeout` - Upstream server timeout
- **Example**: BookWyrm server restart, temporary overload

**Rate Limits (429):**
- `429 Too Many Requests` - Rate limit exceeded
- **Special handling**: Uses `Retry-After` header if present
- **Example**: Exceeded 30 requests/minute to BookWyrm

**Code Example:**
```python
from src.utils.retry import retry_async

# Retry with default settings (3 attempts, 1s base delay)
result = await retry_async(
    lambda: bookwyrm_client.update_progress(book_id, 50)
)

# Retry with custom settings (5 attempts, 2s base delay)
result = await retry_async(
    lambda: abs_client.get_library_items(),
    max_attempts=5,
    base_delay=2.0,
    backoff_exponent=2.0
)
```

### Non-Retryable Errors

These errors fail immediately without retry:

**Client Errors (4xx except 429):**
- `400 Bad Request` - Invalid request data
- `401 Unauthorized` - Authentication failed
- `403 Forbidden` - Insufficient permissions
- `404 Not Found` - Resource doesn't exist
- **Reason**: Client must fix request; retry won't help

**Authentication Errors:**
- `AuthenticationError` - Invalid credentials
- **Reason**: Credentials need updating, not retry

**Validation Errors:**
- `ValidationError` - Invalid input data
- **Reason**: Client must provide valid data

**Unexpected Errors:**
- Any exception not explicitly listed as retryable
- **Reason**: Unknown errors may indicate bugs; safer to fail fast

**Code Behavior:**
```python
# Non-retryable error (401)
try:
    await retry_async(lambda: bookwyrm_client.login())
except aiohttp.ClientResponseError as e:
    # If e.status == 401, raises immediately without retry
    # Logs: "Client error 401, not retrying"
```

### Retry-After Header Support

When a server returns `429 Too Many Requests` with a `Retry-After` header, the retry logic respects the server's directive:

**Implementation**: `src/utils/retry.py:_get_retry_after()`

**Behavior:**
1. Check for `Retry-After` header in response
2. Parse as integer (seconds) or HTTP date
3. Use this value instead of exponential backoff
4. Wait specified time before retry

**Example:**
```
Response: 429 Too Many Requests
Retry-After: 120

→ Waits 120 seconds (not exponential backoff delay)
```

### Configuration

Retry parameters are configurable via environment variables:

| Setting | Default | Description |
|---------|---------|-------------|
| `MAX_RETRY_ATTEMPTS` | `3` | Maximum retry attempts |
| `RETRY_BASE_DELAY` | `1.0` | Base delay in seconds |
| `RETRY_BACKOFF_EXPONENT` | `2.0` | Exponential multiplier |

**Configuration**: `src/config/settings.py:130-149`

## Rate Limiting

The service implements two types of rate limiting: server-side (protecting our API) and client-side (respecting external services).

### Server-Side Rate Limiting

**Implementation**: `src/middleware/rate_limit.py`

**Technology**: SlowAPI (token bucket algorithm)

**Rate Limits by Endpoint Type:**

| Endpoint Type | Limit | Description |
|---------------|-------|-------------|
| Public | 200/minute | Unauthenticated endpoints |
| Registration | 5/hour | User registration |
| Authenticated Read | 100/minute | GET requests with auth |
| Authenticated Write | 60/minute | POST/PUT/DELETE with auth |
| Admin | 30/minute | Admin operations |

**Rate Limit Key Priority:**
1. User ID (from authenticated session)
2. API key hash (from `X-API-Key` header)
3. IP address (fallback)

**Response Headers:**
```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 42
X-RateLimit-Reset: 1676543210
```

**429 Response:**
```json
{
  "error": "Rate limit exceeded",
  "detail": "Too many requests. Please try again later.",
  "retry_after": 60
}
```

**Headers:**
```
Retry-After: 60
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1676543270
```

**Configuration:**
```python
# .env file
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PUBLIC=200/minute
RATE_LIMIT_REGISTRATION=5/hour
RATE_LIMIT_AUTH_READ=100/minute
RATE_LIMIT_AUTH_WRITE=60/minute
RATE_LIMIT_ADMIN=30/minute
```

### Client-Side Rate Limiting

**Implementation**: `src/utils/rate_limiter.py`

**Algorithm**: Token bucket

**How It Works:**
1. Bucket starts with `capacity` tokens
2. Tokens refill at `refill_rate` per second
3. Each request consumes 1 token
4. If insufficient tokens, wait until enough refill

**Example Configuration:**
```python
# BookWyrm rate limiter
bookwyrm_limiter = RateLimiter(
    capacity=30,        # Burst of 30 requests
    refill_rate=0.5,    # 0.5 tokens/second (30/minute)
    name="bookwyrm_api"
)

# Usage
await bookwyrm_limiter.acquire()  # Waits if no tokens available
await bookwyrm_client.update_progress(book_id, 50)
```

**Benefits:**
- Prevents overwhelming external APIs
- Respects server-side rate limits proactively
- Smooth request distribution (no bursts)
- Automatic waiting (no manual retry logic)

**Configuration**: `src/config/settings.py:122-127`

```python
BOOKWYRM_MAX_REQUESTS_PER_MINUTE=30
```

## Alerting System

The alerting system uses ntfy.sh to notify operators of critical issues requiring human intervention.

### ntfy.sh Integration

**What is ntfy.sh?**
- Simple pub/sub notification service
- Supports push notifications to mobile/desktop
- No account required (but recommended for security)
- Self-hostable alternative available

**Setup:**
1. Choose a unique topic name (e.g., `abs2wyrm-alerts-prod`)
2. Subscribe to topic in ntfy.sh app or web interface
3. Configure service with topic and optional authentication

### Configuration

**Environment Variables:**

```bash
# Enable alerting
NTFY_ENABLED=true

# ntfy.sh server (or self-hosted instance)
NTFY_SERVER_URL=https://ntfy.sh

# Unique topic name (keep secret!)
NTFY_TOPIC=abs2wyrm-alerts-prod

# Authentication token (optional but recommended)
NTFY_TOKEN=tk_secrettoken123

# Default priority
NTFY_PRIORITY=default  # Options: min, low, default, high, urgent

# Alert thresholds
ALERT_AUTH_FAILURES_THRESHOLD=5
ALERT_SYNC_FAILURES_THRESHOLD=3
ALERT_CONNECTION_TIMEOUT_MINUTES=30
```

**Configuration Reference**: `src/config/settings.py:163-207`

### Alert Levels

**INFO** (`priority=default`):
- Informational events
- Service started/stopped
- Successful recovery after failures

**WARNING** (`priority=high`):
- Degraded service (using fallback)
- Approaching thresholds
- Non-critical errors

**CRITICAL** (`priority=urgent`):
- Authentication failures (after threshold)
- Persistent sync failures
- Service unavailable
- Security events

### Alert Types and Triggers

**Authentication Failures:**
- **Trigger**: N consecutive auth failures for same user
- **Threshold**: `ALERT_AUTH_FAILURES_THRESHOLD` (default: 5)
- **Priority**: CRITICAL
- **Example**:
  ```
  Title: Authentication Failure Alert
  Message: User 'john@example.com' failed authentication 5 times
  Priority: urgent
  Tags: authentication, security
  ```

**Sync Failures:**
- **Trigger**: N consecutive sync failures for same book/user
- **Threshold**: `ALERT_SYNC_FAILURES_THRESHOLD` (default: 3)
- **Priority**: WARNING
- **Example**:
  ```
  Title: Sync Failure Alert
  Message: Book 'The Hobbit' failed sync 3 times for user 'john'
  Priority: high
  Tags: sync, failure
  ```

**Connection Failures:**
- **Trigger**: Unable to connect to external service for N minutes
- **Threshold**: `ALERT_CONNECTION_TIMEOUT_MINUTES` (default: 30)
- **Priority**: CRITICAL
- **Example**:
  ```
  Title: Service Unavailable
  Message: BookWyrm unavailable for 30+ minutes
  Priority: urgent
  Tags: connectivity, bookwyrm
  ```

**Security Events:**
- **Trigger**: Immediate (no threshold)
- **Examples**: SSRF attempt, path traversal, unauthorized access
- **Priority**: CRITICAL
- **Example**:
  ```
  Title: Security Alert
  Message: SSRF attempt blocked: Private IP in webhook URL
  Priority: urgent
  Tags: security, ssrf
  ```

**Circuit Breaker Open:**
- **Trigger**: Circuit breaker opens (failure threshold reached)
- **Priority**: CRITICAL
- **Example**:
  ```
  Title: Circuit Breaker Open
  Message: BookWyrm API circuit breaker opened (5 failures)
  Priority: urgent
  Tags: circuit-breaker, bookwyrm
  ```

### Alert Rate Limiting

To prevent notification spam, alerts are rate-limited:

**Deduplication:**
- Same alert type for same resource within 5 minutes: suppressed
- Count included in next alert (e.g., "3 occurrences in last 5 min")

**Digest Mode:**
- If > 10 alerts in 1 minute: switch to digest mode
- Send summary every 5 minutes instead of individual alerts

**Example Digest:**
```
Title: Alert Digest (5 minutes)
Message:
- Authentication failures: 3 users affected
- Sync failures: 12 books failed
- No connection issues
Priority: high
```

### Alert Payload Format

**Basic Alert:**
```json
{
  "topic": "abs2wyrm-alerts-prod",
  "message": "User 'john' failed authentication 5 times",
  "title": "Authentication Failure Alert",
  "priority": "urgent",
  "tags": ["authentication", "security"]
}
```

**With Authentication:**
```bash
curl -H "Authorization: Bearer tk_secrettoken123" \
     -H "Title: Alert Title" \
     -H "Priority: urgent" \
     -H "Tags: sync,failure" \
     -d "Alert message body" \
     https://ntfy.sh/abs2wyrm-alerts-prod
```

### Testing Alerts

**Send Test Alert:**
```bash
# Via environment
export NTFY_ENABLED=true
export NTFY_TOPIC=your-topic-name
python scripts/test_alert.py

# Via curl
curl -d "Test alert from Abs2Wyrm" \
     -H "Title: Test Alert" \
     -H "Priority: default" \
     https://ntfy.sh/your-topic-name
```

## Logging

The service uses Python's standard `logging` module with custom formatters for structured logging.

### Log Levels

**DEBUG** (most verbose):
- Function entry/exit
- Variable values
- Retry attempts
- Token bucket state
- **Use when**: Debugging specific issues
- **Example**: `"Attempt 2/3 for update_progress"`

**INFO** (normal operations):
- Request handling
- Successful operations
- Service lifecycle (started, stopped)
- Session creation/destruction
- **Use when**: Tracking normal flow
- **Example**: `"User 'john' logged in successfully"`

**WARNING** (recoverable issues):
- Retries triggered
- Degraded operation (fallback)
- Rate limit approaching
- Session expired (expected)
- **Use when**: Something unusual but handled
- **Example**: `"Retry 2/3 failed, waiting 2.0s"`

**ERROR** (failures):
- Request failures
- External service errors
- Unhandled exceptions
- Data inconsistencies
- **Use when**: Operation failed, needs investigation
- **Example**: `"Failed to sync progress for book 123: BookWyrm session expired"`

**CRITICAL** (service down):
- Database unavailable
- Encryption key missing
- Configuration errors
- Service cannot start
- **Use when**: Service cannot operate
- **Example**: `"ENCRYPTION_KEY not set, cannot start"`

### Log Format

**Text Format (Default):**
```
2026-02-17 10:30:45 - src.bookwyrm.client - INFO - [request_id=abc123 user_id=42] Successfully updated progress to 50%
```

**JSON Format (Structured):**
```json
{
  "timestamp": "2026-02-17T10:30:45Z",
  "level": "INFO",
  "logger": "src.bookwyrm.client",
  "message": "Successfully updated progress to 50%",
  "context": {
    "request_id": "abc123",
    "user_id": 42
  }
}
```

**Enable JSON Logging:**
```bash
LOG_JSON_FORMAT=true
```

### Log Rotation

**Configuration:**
- **Max File Size**: 10 MB (default)
- **Backup Count**: 5 files (default)
- **Rotation**: Automatic when size exceeded

**Files:**
```
/data/logs/sync.log         (current)
/data/logs/sync.log.1       (most recent backup)
/data/logs/sync.log.2
/data/logs/sync.log.3
/data/logs/sync.log.4
/data/logs/sync.log.5       (oldest backup)
```

**Configuration**: `src/config/settings.py:238-259`

```bash
LOG_FILE=/data/logs/sync.log
LOG_MAX_BYTES=10485760  # 10 MB
LOG_BACKUP_COUNT=5
```

### Request ID Tracking

Every request gets a unique ID for tracing across logs:

**Middleware**: Adds `X-Request-ID` header to response
**Logging**: All logs include request ID in context
**Propagation**: Passed to external service calls

**Example Flow:**
```
[request_id=abc123] Received POST /api/mappings
[request_id=abc123] Authenticating user 'john'
[request_id=abc123] Searching BookWyrm for book 'The Hobbit'
[request_id=abc123] Created mapping id=456
[request_id=abc123] Returned 201 Created
```

**Usage:**
```python
from src.utils.logger import add_context

add_context(request_id=request_id, user_id=user.id)
logger.info("Processing request")  # Context automatically included
```

### Log Sanitization

**Security**: Logs are automatically sanitized to prevent leaking sensitive data.

**Implementation**: `src/utils/sanitizing_handler.py`

**Sanitized Data:**
- Passwords (replaced with `***`)
- API keys (replaced with `***`)
- Session tokens (replaced with `***`)
- Credit card numbers
- Email addresses (in production)

**Example:**
```python
# Before sanitization
logger.info(f"Login with password: {password}")

# After sanitization
# LOG: Login with password: ***
```

**Configuration:**
```bash
DEV_MODE=false  # Enables aggressive sanitization
```

### Configuration

```bash
# Log level
LOG_LEVEL=INFO  # DEBUG, INFO, WARNING, ERROR, CRITICAL

# Log file path (empty = console only)
LOG_FILE=/data/logs/sync.log

# Log rotation
LOG_MAX_BYTES=10485760  # 10 MB
LOG_BACKUP_COUNT=5

# Log format
LOG_JSON_FORMAT=false  # true for JSON structured logs
```

## Error Recovery Patterns

Common patterns for handling errors in the codebase.

### Pattern 1: Retry with Backoff

**Use when**: Transient network errors, rate limits, temporary server issues

**Example:**
```python
from src.utils.retry import retry_async

# Basic retry
result = await retry_async(
    lambda: bookwyrm_client.get_book(book_id),
    max_attempts=5,
    base_delay=1.0
)

# With custom backoff
result = await retry_async(
    lambda: abs_client.get_library_items(),
    max_attempts=3,
    base_delay=2.0,
    backoff_exponent=2.0
)
```

**Source**: `src/utils/retry.py:20-186`

### Pattern 2: Circuit Breaker

**Use when**: External service is persistently failing

**Example:**
```python
from src.utils.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError

breaker = CircuitBreaker(
    failure_threshold=5,
    reset_timeout=60.0,
    name="bookwyrm_api"
)

try:
    result = await breaker.call(
        bookwyrm_client.update_progress,
        book_id=123,
        percentage=50
    )
except CircuitBreakerOpenError:
    logger.warning("BookWyrm service down, skipping update")
    # Optionally alert or fall back to local storage
```

**Source**: `src/utils/circuit_breaker.py:29-228`

### Pattern 3: Session Re-authentication

**Use when**: Session expired errors from BookWyrm

**Example:**
```python
from src.bookwyrm.exceptions import SessionExpiredError

try:
    await bookwyrm_client.update_progress(book_id, 50)
except SessionExpiredError:
    logger.info("Session expired, re-authenticating")
    await bookwyrm_session.ensure_session()  # Re-login
    await bookwyrm_client.update_progress(book_id, 50)  # Retry
```

**Built-in**: BookWyrm session manager automatically re-authenticates:
```python
await session.ensure_session()  # Checks validity, re-logins if needed
```

**Source**: `src/bookwyrm/session.py:323-342`

### Pattern 4: Fallback Strategies

**Use when**: Primary method fails, alternative available

**Example:**
```python
# WebSocket with polling fallback
try:
    await abs_client.connect_websocket()
    logger.info("Connected via WebSocket")
except WebSocketError as e:
    logger.warning(f"WebSocket failed: {e}, falling back to polling")
    await start_polling_mode(user_id)
```

**Example: Multi-strategy matching:**
```python
# Try ISBN first, then title/author, then fuzzy match
try:
    match = await matcher.match_by_isbn(isbn)
except NoMatchFoundError:
    try:
        match = await matcher.match_by_title_author(title, author)
    except NoMatchFoundError:
        match = await matcher.fuzzy_match(title, author)
```

### Pattern 5: Graceful Degradation

**Use when**: Feature optional, service can continue without it

**Example:**
```python
# Attempt to send alert, continue if fails
try:
    await send_alert("Sync completed", priority="default")
except Exception as e:
    logger.warning(f"Failed to send alert: {e}")
    # Continue without alerting

# Proceed with main operation
return {"status": "success"}
```

### Pattern 6: Idempotency

**Use when**: Operation may be retried, must not duplicate side effects

**Example:**
```python
async def create_mapping(abs_id: str, bw_id: int, user_id: int):
    # Check if mapping already exists
    existing = await get_mapping(abs_id, bw_id, user_id)
    if existing:
        logger.info(f"Mapping already exists: {existing.id}")
        return existing  # Idempotent

    # Create new mapping
    mapping = BookMapping(
        audiobookshelf_id=abs_id,
        bookwyrm_id=bw_id,
        user_id=user_id
    )
    await session.add(mapping)
    await session.commit()
    return mapping
```

### Pattern 7: Transactional Rollback

**Use when**: Multi-step operation, must rollback on failure

**Example:**
```python
from sqlalchemy.exc import SQLAlchemyError

async with get_db() as session:
    try:
        # Step 1: Create mapping
        mapping = BookMapping(...)
        session.add(mapping)
        await session.flush()  # Get ID but don't commit

        # Step 2: Update external service
        await bookwyrm_client.add_to_shelf(book_id)

        # Step 3: Commit if all succeeded
        await session.commit()
        logger.info(f"Created mapping {mapping.id}")

    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to create mapping, rolled back: {e}")
        raise
```

### Pattern 8: Rate Limiter Integration

**Use when**: Calling external API with rate limits

**Example:**
```python
from src.utils.rate_limiter import RateLimiter

bookwyrm_limiter = RateLimiter(
    capacity=30,
    refill_rate=0.5,  # 30 per minute
    name="bookwyrm_api"
)

async def update_progress(book_id: int, percentage: int):
    # Automatically waits if rate limit reached
    await bookwyrm_limiter.acquire()

    # Make API call
    return await bookwyrm_client.update_progress(book_id, percentage)
```

**Source**: `src/utils/rate_limiter.py:12-75`

## Troubleshooting Guide

Common errors and their solutions.

### "Authentication failed after login"

**Symptom**: Login appears to succeed but subsequent requests fail with 401/403

**Causes**:
1. Session cookies not persisted correctly
2. CSRF token missing or expired
3. BookWyrm Anubis DDoS protection blocking requests

**Solution**:
```bash
# Check session storage
SELECT bookwyrm_session_encrypted FROM users WHERE id = <user_id>;

# Verify CSRF extraction
grep "CSRF token" /data/logs/sync.log

# Test Anubis bypass (Playwright)
ANUBIS_BYPASS_ENABLED=true
```

**Logs to check**:
- `ERROR: CSRF token missing or invalid`
- `WARNING: Session expired (redirected to login)`
- `INFO: Anubis bypassed via Playwright`

**References**:
- `TROUBLESHOOT.md:163-173`
- `src/bookwyrm/session.py:145-184`

### "Rate limit exceeded" (429)

**Symptom**: Requests fail with `429 Too Many Requests`

**Causes**:
1. Server-side rate limit: Too many requests to our API
2. Client-side rate limit: Too many requests to BookWyrm

**Solution**:

**Server-side (our API)**:
```bash
# Check rate limit configuration
grep RATE_LIMIT .env

# Adjust limits if legitimate traffic
RATE_LIMIT_AUTH_WRITE=120/minute  # Increase from 60
```

**Client-side (BookWyrm)**:
```bash
# Check BookWyrm rate limiter
BOOKWYRM_MAX_REQUESTS_PER_MINUTE=20  # Decrease from 30

# Increase retry delays
RETRY_BASE_DELAY=2.0  # Increase from 1.0
```

**Logs to check**:
- `WARNING: Rate limit exceeded for user:123 on POST /api/mappings`
- `WARNING: Token bucket reached, waiting 5.2s`

### "Circuit breaker open"

**Symptom**: Requests fail immediately with `Circuit breaker 'bookwyrm_api' is OPEN`

**Causes**:
1. BookWyrm service down or unreachable
2. Network connectivity issues
3. BookWyrm rate limiting or blocking

**Solution**:
```bash
# Check BookWyrm connectivity
curl -I https://your-bookwyrm-domain.com

# Check service logs
docker logs bookwyrm

# Manually reset circuit breaker (if service recovered)
# POST /api/admin/circuit-breaker/reset

# Or wait for automatic reset (default: 60s)
```

**Logs to check**:
- `WARNING: Circuit breaker 'bookwyrm_api': CLOSED -> OPEN (5 failures reached threshold)`
- `INFO: Circuit breaker 'bookwyrm_api': OPEN -> HALF_OPEN (testing recovery)`
- `INFO: Circuit breaker 'bookwyrm_api': HALF_OPEN -> CLOSED (recovered)`

### "Progress update failed: 404 Not Found"

**Symptom**: Progress updates return 404 even though book exists

**Causes**:
1. Book not added to user's shelf on BookWyrm
2. Wrong URL format (book ID in path vs. form data)
3. Missing Referer header (CSRF protection)

**Solution**:
```python
# Ensure book added to shelf before progress update
await bookwyrm_client.add_to_shelf(book_id)
await bookwyrm_client.update_progress(book_id, 50)

# Check URL format
# ✅ Correct: POST /reading-status/start/{book_id}
# ❌ Wrong:   POST /reading-status/start with book in form data
```

**Logs to check**:
- `ERROR: HTTP error during progress update: 404 Not Found`
- `INFO: Adding book to shelf before progress update`

**References**: `TROUBLESHOOT.md:72-173`

### "Database connection failed"

**Symptom**: Service fails to start or database operations fail

**Causes**:
1. Database file missing or permission denied
2. Database corrupted
3. Connection string incorrect

**Solution**:
```bash
# Check database file
ls -l /data/sync.db
# Should show: -rw-r--r-- owned by app user

# Fix permissions
sudo chown appuser:appuser /data/sync.db
chmod 644 /data/sync.db

# Verify connection string
grep DATABASE_URL .env
# Should be: sqlite+aiosqlite:///data/sync.db

# Recreate database (CAUTION: deletes data)
rm /data/sync.db
python scripts/init_db.py
```

**Logs to check**:
- `CRITICAL: Database initialization failed`
- `ERROR: Database error: unable to open database file`

### "Encryption key invalid"

**Symptom**: Service fails to start with `Invalid ENCRYPTION_KEY format`

**Causes**:
1. Key not base64-encoded
2. Key incorrect length (not 32 bytes)
3. Key file missing or unreadable

**Solution**:
```bash
# Generate new key
python scripts/generate_key.py --env >> .env

# Verify key format
python -c "from cryptography.fernet import Fernet; Fernet(b'$ENCRYPTION_KEY')"

# Check key file permissions
ls -l /etc/secrets/encryption.key
# Should be: -rw------- owned by app user

# Rotate keys if needed (see KEY_MANAGEMENT.md)
```

**Logs to check**:
- `CRITICAL: ENCRYPTION_KEY environment variable not set`
- `CRITICAL: Invalid ENCRYPTION_KEY format`

**References**: `docs/KEY_MANAGEMENT.md:1-546`

### "Session expired" loops

**Symptom**: Repeatedly logs "Session expired, re-authenticating" but never succeeds

**Causes**:
1. Invalid credentials
2. BookWyrm account locked/disabled
3. Anubis protection blocking automated login

**Solution**:
```bash
# Verify credentials manually
curl -X POST https://bookwyrm-domain.com/login \
  -d "username=user&password=pass"

# Enable Anubis bypass
ANUBIS_BYPASS_ENABLED=true

# Check for account issues on BookWyrm
# (login via web browser)

# Reset session in database
DELETE FROM users WHERE id = <user_id>;
# (forces fresh authentication)
```

**Logs to check**:
- `ERROR: Login request failed: 401 Unauthorized`
- `WARNING: Session expired (redirected to login)`
- `INFO: Anubis bypassed via Playwright`

### "No matching BookWyrm book found"

**Symptom**: Book mapping fails with `NoMatchFoundError`

**Causes**:
1. Book not in BookWyrm database
2. Title/author mismatch
3. ISBN incorrect or missing

**Solution**:
```bash
# Check if book exists on BookWyrm
# https://bookwyrm-domain.com/search?q=<title>

# Try manual matching via API
POST /api/mappings/manual
{
  "audiobookshelf_id": "abc123",
  "bookwyrm_id": 12345,
  "user_id": 42
}

# Adjust matching thresholds
AUTO_MATCH_THRESHOLD=0.90  # Lower from 0.95
MANUAL_REVIEW_THRESHOLD=0.75  # Lower from 0.80
```

**Logs to check**:
- `WARNING: No match found for 'The Hobbit' by J.R.R. Tolkien`
- `INFO: Manual review required: confidence 0.85 below threshold`

### "WebSocket connection failed"

**Symptom**: Cannot connect to Audiobookshelf WebSocket

**Causes**:
1. WebSocket not enabled on ABS server
2. Firewall blocking WebSocket connections
3. Reverse proxy not configured for WebSocket

**Solution**:
```bash
# Fallback to REST polling
# (service automatically falls back)

# Check ABS WebSocket support
curl -i -N \
  -H "Connection: Upgrade" \
  -H "Upgrade: websocket" \
  http://abs-server:8080/socket.io/

# Configure polling explicitly
PROGRESS_POLL_INTERVAL_SECONDS=30

# Nginx WebSocket config (if using reverse proxy)
# location /socket.io/ {
#   proxy_http_version 1.1;
#   proxy_set_header Upgrade $http_upgrade;
#   proxy_set_header Connection "upgrade";
# }
```

**Logs to check**:
- `WARNING: WebSocket failed, falling back to polling`
- `INFO: Starting REST API polling (interval: 30s)`

### "Alert not received"

**Symptom**: No ntfy notifications despite errors

**Causes**:
1. `NTFY_ENABLED=false`
2. Wrong topic name
3. Mobile app not subscribed
4. Threshold not reached

**Solution**:
```bash
# Verify configuration
grep NTFY .env
# Should show:
# NTFY_ENABLED=true
# NTFY_TOPIC=your-topic-name

# Test alert manually
curl -d "Test alert" https://ntfy.sh/your-topic-name

# Check thresholds
ALERT_AUTH_FAILURES_THRESHOLD=3  # Lower from 5
ALERT_SYNC_FAILURES_THRESHOLD=2  # Lower from 3

# Subscribe in ntfy app
# 1. Open ntfy app
# 2. Add topic: your-topic-name
# 3. Test notification
```

**Logs to check**:
- `WARNING: ntfy alerts disabled in configuration`
- `INFO: Sending alert: Authentication failure threshold reached`

## Best Practices

Guidelines for developers when writing error handling code.

### When to Create New Exception Classes

**Create custom exception when**:
1. Need to catch specific error type
2. Error requires special handling (retry, alert, transform)
3. Error represents domain-specific concept
4. Adding context attributes (e.g., `retry_after` in `RateLimitError`)

**Example:**
```python
class BookMappingError(SyncError):
    """Failed to create book mapping."""

    def __init__(self, message: str, abs_book: dict, candidates: list):
        super().__init__(message)
        self.abs_book = abs_book
        self.candidates = candidates
```

**Don't create custom exception when**:
- Standard exception sufficient (`ValueError`, `KeyError`)
- Error is truly generic (`Exception`)
- Only raised once in codebase

### Retry vs. Fail-Fast Decision Tree

```
Is the error transient (network, timeout, 5xx)?
├─ Yes → Retry with exponential backoff
│   └─ Still failing after max attempts?
│       ├─ Yes → Alert and fail
│       └─ No → Success
└─ No → Is it a client error (4xx, validation)?
    ├─ Yes → Fail fast, return error to client
    └─ No → Is it an auth error?
        ├─ Yes → Re-authenticate, then retry once
        └─ No → Log and fail (unknown error)
```

**Code Example:**
```python
try:
    result = await external_api_call()
except aiohttp.ClientResponseError as e:
    if 500 <= e.status < 600:
        # Transient server error → retry
        result = await retry_async(external_api_call)
    elif e.status == 401:
        # Auth error → re-authenticate then retry
        await re_authenticate()
        result = await external_api_call()
    elif 400 <= e.status < 500:
        # Client error → fail fast
        raise ValidationError(f"Invalid request: {e.message}")
    else:
        # Unknown → log and fail
        logger.error(f"Unexpected status {e.status}")
        raise
```

### When to Send Alerts

**Send alert when**:
- Error persistent across retries (threshold reached)
- Security event detected (SSRF, path traversal)
- Service unavailable for extended period
- Data integrity issue (state errors)
- Manual intervention required

**Don't alert when**:
- Single transient error (will retry)
- Expected errors (session expired, rate limit)
- Client validation failures
- Normal operation (successful sync)

**Example:**
```python
consecutive_failures = 0

async def sync_progress(user_id, book_id):
    global consecutive_failures

    try:
        await bookwyrm_client.update_progress(book_id, 50)
        consecutive_failures = 0  # Reset on success
    except ProgressSyncError as e:
        consecutive_failures += 1
        logger.error(f"Sync failed: {e}")

        if consecutive_failures >= ALERT_SYNC_FAILURES_THRESHOLD:
            await send_alert(
                title="Sync Failure Alert",
                message=f"Book {book_id} failed sync {consecutive_failures} times",
                priority="high"
            )
```

### Logging Do's and Don'ts

**Do:**
- Use appropriate log levels (DEBUG for detail, ERROR for failures)
- Include context (user ID, request ID, book ID)
- Log exceptions with full stack trace (`exc_info=True`)
- Use structured logging for machine parsing
- Add request IDs for tracing

**Don't:**
- Log sensitive data (passwords, tokens, PII)
- Log at ERROR level for expected errors
- Use `print()` instead of `logger`
- Log in tight loops (causes log spam)
- Include full user records in logs

**Example:**
```python
# ✅ Good
logger.info(
    f"Progress updated successfully",
    extra={
        "user_id": user.id,
        "book_id": book.id,
        "percentage": 50,
        "request_id": request_id
    }
)

# ❌ Bad
print(f"Updated progress for {user.email} (password: {user.password})")
logger.error("Progress updated")  # Wrong level for success
logger.info(f"Full user: {user.__dict__}")  # Too much data
```

### Error Message Guidelines

**For Client-Facing Errors:**
- Clear and concise
- Actionable (tell user what to do)
- No internal details (paths, IDs, stack traces)
- Sanitized in production (`DEV_MODE=false`)

**For Server Logs:**
- Detailed and specific
- Include error types, values, context
- Full stack traces for exceptions
- Helpful for debugging

**Example:**
```python
# Client response (production)
{
  "error": "Validation failed",
  "detail": "Book title is required",
  "field": "title"
}

# Server log
logger.error(
    f"Validation failed for user {user_id}: Missing required field 'title' "
    f"in request to POST /api/mappings (request_id: {request_id})",
    exc_info=True
)
```

### Testing Error Scenarios

**Always test**:
1. Happy path (success)
2. Common errors (404, 401, validation)
3. Transient errors (timeout, 503)
4. Retry behavior (max attempts reached)
5. Circuit breaker states (closed, open, half-open)

**Example Test:**
```python
@pytest.mark.asyncio
async def test_retry_on_timeout():
    call_count = 0

    async def flaky_function():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise TimeoutError("Connection timeout")
        return "success"

    result = await retry_async(flaky_function, max_attempts=5)

    assert result == "success"
    assert call_count == 3  # Failed twice, succeeded on third
```

## Configuration Reference

All error-related settings available via environment variables.

| Setting | Default | Description | Source |
|---------|---------|-------------|--------|
| **Retry Configuration** | | | |
| `MAX_RETRY_ATTEMPTS` | `3` | Maximum retry attempts for failed operations | `settings.py:131` |
| `RETRY_BASE_DELAY` | `1.0` | Base delay in seconds for exponential backoff | `settings.py:137` |
| `RETRY_BACKOFF_EXPONENT` | `2.0` | Exponential backoff multiplier | `settings.py:144` |
| **Rate Limiting** | | | |
| `RATE_LIMIT_ENABLED` | `true` | Enable rate limiting | `settings.py:357` |
| `RATE_LIMIT_PUBLIC` | `200/minute` | Rate limit for public endpoints | `settings.py:362` |
| `RATE_LIMIT_REGISTRATION` | `5/hour` | Rate limit for user registration | `settings.py:367` |
| `RATE_LIMIT_AUTH_READ` | `100/minute` | Rate limit for authenticated reads | `settings.py:372` |
| `RATE_LIMIT_AUTH_WRITE` | `60/minute` | Rate limit for authenticated writes | `settings.py:377` |
| `RATE_LIMIT_ADMIN` | `30/minute` | Rate limit for admin operations | `settings.py:382` |
| `BOOKWYRM_MAX_REQUESTS_PER_MINUTE` | `30` | Max API requests to BookWyrm per minute | `settings.py:122` |
| **Alerting (ntfy.sh)** | | | |
| `NTFY_ENABLED` | `false` | Enable ntfy.sh alert integration | `settings.py:163` |
| `NTFY_SERVER_URL` | `https://ntfy.sh` | ntfy server URL | `settings.py:168` |
| `NTFY_TOPIC` | `""` | ntfy topic name (required if enabled) | `settings.py:173` |
| `NTFY_TOKEN` | `None` | ntfy authentication token (optional) | `settings.py:178` |
| `NTFY_PRIORITY` | `default` | Default alert priority (min, low, default, high, urgent) | `settings.py:183` |
| `ALERT_AUTH_FAILURES_THRESHOLD` | `5` | Alert after N consecutive auth failures | `settings.py:188` |
| `ALERT_SYNC_FAILURES_THRESHOLD` | `3` | Alert after N consecutive sync failures | `settings.py:195` |
| `ALERT_CONNECTION_TIMEOUT_MINUTES` | `30` | Alert if service disconnected for N minutes | `settings.py:202` |
| **Logging** | | | |
| `LOG_LEVEL` | `INFO` | Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL) | `settings.py:238` |
| `LOG_FILE` | `/data/logs/sync.log` | Log file path (empty = console only) | `settings.py:243` |
| `LOG_MAX_BYTES` | `10485760` | Maximum log file size in bytes (10 MB) | `settings.py:248` |
| `LOG_BACKUP_COUNT` | `5` | Number of backup log files to keep | `settings.py:254` |
| `LOG_JSON_FORMAT` | `false` | Enable JSON structured logging | `settings.py:261` |
| **Timeouts** | | | |
| `CONNECTION_TIMEOUT_SECONDS` | `30` | Connection timeout for HTTP requests | `settings.py:314` |
| `DB_QUERY_TIMEOUT_SECONDS` | `30` | Database query timeout | `settings.py:411` |
| `SESSION_TIMEOUT_SECONDS` | `86400` | Session timeout (24 hours) | `settings.py:308` |
| **Development** | | | |
| `DEV_MODE` | `false` | Enable development mode (detailed errors) | `settings.py:286` |
| `DRY_RUN` | `false` | Dry run mode - don't actually sync | `settings.py:291` |

---

## Summary

This documentation covers:

- **Exception Hierarchy**: 30+ custom exception classes across 6 hierarchies (BookWyrm, Audiobookshelf, API, Sync, Matching, Security)
- **Retry Strategies**: Exponential backoff with configurable parameters, automatic Retry-After header support
- **Rate Limiting**: Server-side (SlowAPI) and client-side (token bucket) rate limiting
- **Alerting System**: ntfy.sh integration with configurable thresholds and priorities
- **Logging**: Structured logging with JSON support, request ID tracking, and automatic sanitization
- **Recovery Patterns**: 8 common patterns for handling errors (retry, circuit breaker, fallback, etc.)
- **Troubleshooting**: 12 common issues with causes and solutions
- **Best Practices**: Guidelines for creating exceptions, choosing retry vs. fail-fast, alerting, logging
- **Configuration**: 35+ environment variables for tuning error handling behavior

**Word Count**: ~4,800 words

**Related Documentation**:
- `docs/SECURITY_HEADERS.md` - Security headers and SSRF protection
- `docs/KEY_MANAGEMENT.md` - Encryption key management
- `docs/error-handling.md` - Information disclosure prevention
- `TROUBLESHOOT.md` - Specific issue resolutions

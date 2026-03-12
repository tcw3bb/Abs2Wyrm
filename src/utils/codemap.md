# src/utils - Codemap

## Responsibility

This folder provides cross-cutting utility functions and infrastructure for the Abs2Wyrm sync service. It handles:

- **Logging & Observability**: Structured logging with context, log sanitization, and operational alerting
- **Security**: Input validation, SSRF protection, password policies, audit logging, token generation
- **Resilience**: Retry logic with exponential backoff, circuit breaker pattern, rate limiting
- **Integration**: External ISBN lookups (OpenLibrary, Google Books), date format conversion

## Design

### Key Patterns

1. **Logging Infrastructure**
   - `JSONFormatter` / `ContextFormatter` for structured logging
   - `SanitizingHandler` wrapper that redacts sensitive data from all log output
   - ContextVar-based request-scoped context injection

2. **Security Layers**
   - `log_sanitizer.py`: Regex patterns redact passwords, API keys, tokens, emails, SSNs from logs
   - `ssrf_protection.py`: URL validation blocking private IPs, cloud metadata endpoints
   - `path_validator.py`: Directory traversal prevention for database/log paths
   - `password_validator.py`: Enforces 12+ chars, uppercase, lowercase, number, special char

3. **Resilience Patterns**
   - `retry.py`: Async retry with exponential backoff, respects Retry-After headers
   - `circuit_breaker.py`: Three-state FSM (closed/open/half-open) prevents cascading failures
   - `rate_limiter.py`: Token bucket algorithm for API throttling

4. **Approval Flow**
   - `approval_tokens.py`: HMAC-SHA256 signed tokens with expiry, nonce, and version tracking
   - Protects book create approval/rejection actions

## Flow

### Logging Flow
```
Request -> add_context() -> Log message -> SanitizingHandler
         -> sanitize_log_message() -> Redact sensitive data -> Output
```

### Security Validation Flow
```
User Input -> validate_url() / validate_password_strength() / validate_database_path()
           -> Pass or raise SSRFProtectionError / PasswordValidationError / PathValidationError
```

### Alerting Flow
```
Service Event -> Alerter.send_alert() -> RateLimitTracker.check_rate_limit()
              -> ntfy.sh POST (with retry) -> Log locally if fails
```

### External API Flow
```
ISBN Lookup -> lookup_isbn_openlibrary() [2s delay]
           -> If not found, lookup_isbn_google_books() [2s delay]
           -> Return LibraryMetadata or None
```

## Integration

### Exports (`__init__.py`)
- `setup_logging`, `get_logger`, `add_context`, `clear_context` - logging
- `RateLimiter` - rate limiting

### Used By
- **API Endpoints**: `validators.py`, `security_utils.py`, `error_formatter.py`
- **Sync Service**: `retry.py`, `circuit_breaker.py`, `isbn_lookup.py`, `date_utils.py`
- **Authentication**: `approval_tokens.py`, `security_utils.py`, `audit_logger.py`
- **Monitoring**: `alerting.py` for auth failures, sync errors, security events

### External Integrations
- **ntfy.sh**: Push notifications (config: `ntfy_server_url`, `ntfy_topic`, `ntfy_token`)
- **OpenLibrary API**: ISBN metadata (rate limited ~100 req/5min)
- **Google Books API**: ISBN fallback (rate limited 1000 req/day)

### Database
- `audit_logger.py` writes to `AuditLog` table for compliance tracking

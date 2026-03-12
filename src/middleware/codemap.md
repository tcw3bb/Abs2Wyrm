# Middleware Module

## Responsibility

Provides HTTP request/response processing layer for the FastAPI application. Handles cross-cutting concerns including security hardening, request validation, rate limiting, and observability through metrics.

## Design

### Components

| File | Purpose |
|------|---------|
| `security_headers.py` | Adds HTTP security headers (CSP, HSTS, X-Frame-Options, etc.) |
| `request_size_limit.py` | Rejects oversized requests to prevent DoS attacks |
| `rate_limit.py` | SlowAPI-based rate limiting with tiered limits |
| `metrics.py` | Prometheus metrics for monitoring and alerting |

### Key Patterns

- **Middleware Chain**: Uses Starlette's `BaseHTTPMiddleware` for request/response interception
- **Factory Pattern**: `create_request_size_limit_middleware()` for configurable middleware
- **Priority-based Keys**: Rate limiter uses user ID > API key > IP address hierarchy
- **Configurable Headers**: Security headers can be toggled via constructor parameters

### Architectural Decisions

- In-memory rate limiting storage (easily swappable to Redis)
- Metrics auto-disabled during testing via `PYTEST_CURRENT_TEST` env var
- Request body buffering for chunked requests (no Content-Length) to enforce size limits

## Flow

```
Incoming Request
       |
       v
[RequestSizeLimitMiddleware] --> Reject if > 10MB
       |
       v
[Rate Limiter (SlowAPI)] --> Reject if limit exceeded
       |
       v
[Route Handler] --> Process request
       |
       v
[SecurityHeadersMiddleware] --> Add security headers
       |
       v
Response + Metrics
```

## Integration

### Inbound Dependencies

- `src.config`: Settings for rate limits, request size limits (`get_settings()`)
- `slowapi`: Rate limiting library
- `prometheus_client`: Metrics exposition

### Exported Symbols

```python
# __init__.py exports:
SecurityHeadersMiddleware  # Add security headers to responses
limiter                    # SlowAPI Limiter instance
get_rate_limit_key()       # Key function for rate limiting
```

### Usage in Main App

Middleware is registered in the FastAPI application to process all incoming requests. Metrics are exposed via `/metrics` endpoint for Prometheus scraping.

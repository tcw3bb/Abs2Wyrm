"""
Rate limiting middleware using SlowAPI.

Provides rate limiting for different endpoint types:
- Public endpoints: 200/minute
- User registration: 5/hour
- Authenticated read: 100/minute
- Authenticated write: 60/minute
- Admin operations: 30/minute
"""

import logging

from fastapi import Request, Response
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)


def get_rate_limit_key(request: Request) -> str:
    """
    Get the rate limit key for a request.

    Uses the following priority:
    1. User ID from authenticated user (if available)
    2. API key from X-API-Key header (if available)
    3. Remote IP address

    Args:
        request: FastAPI request object.

    Returns:
        Rate limit key string.
    """
    # Try to get user from request state (set by auth middleware)
    if hasattr(request.state, "user") and request.state.user:
        user_id = getattr(request.state.user, "id", None)
        if user_id:
            return f"user:{user_id}"

    # Try to get API key from headers
    api_key = request.headers.get("X-API-Key")
    if api_key:
        # Use a hash of the API key to avoid storing raw keys
        import hashlib

        key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
        return f"apikey:{key_hash}"

    # Fall back to IP address
    return get_remote_address(request)  # type: ignore[no-any-return]


# Initialize limiter with custom key function
# Note: Rate limiting is automatically disabled in tests (when PYTEST_CURRENT_TEST is set)
import os

_is_testing = (
    os.getenv("PYTEST_CURRENT_TEST") is not None
    or os.getenv("TESTING", "false").lower() == "true"
)

limiter = Limiter(
    key_func=get_rate_limit_key,
    default_limits=[],  # No default limits - set per endpoint
    storage_uri="memory://",  # Use in-memory storage (can be changed to Redis)
    headers_enabled=True,  # Enable X-RateLimit-* headers
    enabled=not _is_testing,  # Disable in testing
)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    """
    Custom handler for rate limit exceeded errors.

    Returns a JSON response with 429 status code and Retry-After header.

    Args:
        request: FastAPI request object.
        exc: RateLimitExceeded exception.

    Returns:
        JSON response with error details.
    """
    from fastapi.responses import JSONResponse

    # Extract retry-after from exception
    retry_after = getattr(exc, "retry_after", 60)

    logger.warning(
        f"Rate limit exceeded for {get_rate_limit_key(request)} "
        f"on {request.method} {request.url.path}"
    )

    return JSONResponse(
        status_code=429,
        content={
            "error": "Rate limit exceeded",
            "detail": "Too many requests. Please try again later.",
            "retry_after": retry_after,
        },
        headers={
            "Retry-After": str(retry_after),
            "X-RateLimit-Limit": str(exc.limit),
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": str(
                int(exc.reset_time) if hasattr(exc, "reset_time") else retry_after
            ),
        },
    )


def get_rate_limits() -> dict[str, str]:
    """
    Get rate limits from configuration.

    Returns:
        Dictionary mapping rate limit type to limit string.
    """
    from src.config import get_settings

    settings = get_settings()

    return {
        "public": settings.rate_limit_public,
        "registration": settings.rate_limit_registration,
        "auth_read": settings.rate_limit_auth_read,
        "auth_write": settings.rate_limit_auth_write,
        "admin": settings.rate_limit_admin,
    }

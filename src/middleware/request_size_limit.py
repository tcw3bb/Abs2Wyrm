"""
Request size limit middleware.

Prevents oversized requests that could cause memory exhaustion or DoS attacks.
Checks Content-Length header and rejects requests exceeding the configured limit.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """
    Middleware to enforce request size limits.

    Checks the Content-Length header and rejects requests that exceed
    the configured maximum size. This prevents memory exhaustion and
    potential DoS attacks from large request bodies.

    Attributes:
        max_size_bytes: Maximum allowed request size in bytes
    """

    def __init__(self, app: Any, max_size_mb: int = 10):
        """
        Initialize request size limit middleware.

        Args:
            app: ASGI application
            max_size_mb: Maximum request size in megabytes (default: 10MB)
        """
        super().__init__(app)
        self.max_size_bytes = max_size_mb * 1024 * 1024
        logger.info(
            f"Request size limit middleware initialized: {max_size_mb}MB "
            f"({self.max_size_bytes} bytes)"
        )

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request and enforce size limit.

        Args:
            request: Incoming HTTP request
            call_next: Next middleware in chain

        Returns:
            HTTP response (413 if oversized, otherwise from downstream)
        """
        # Check Content-Length header if present
        content_length = request.headers.get("content-length")

        if content_length:
            try:
                content_length_int = int(content_length)

                # Reject if exceeds limit
                if content_length_int > self.max_size_bytes:
                    logger.warning(
                        f"Request rejected: Content-Length {content_length_int} bytes "
                        f"exceeds limit of {self.max_size_bytes} bytes "
                        f"(path: {request.url.path})"
                    )
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={
                            "error": "Request too large",
                            "detail": (
                                f"Request size {content_length_int} bytes exceeds "
                                f"maximum allowed size of {self.max_size_bytes} bytes "
                                f"({self.max_size_bytes // (1024 * 1024)}MB)"
                            ),
                            "max_size_bytes": self.max_size_bytes,
                        },
                    )
            except ValueError:
                # Invalid Content-Length header
                logger.warning(
                    f"Invalid Content-Length header: {content_length} "
                    f"(path: {request.url.path})"
                )
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={
                        "error": "Bad request",
                        "detail": "Invalid Content-Length header",
                    },
                )
        else:
            # No Content-Length header (chunked encoding) - enforce actual body size
            # Read the body in chunks and count bytes
            body = b""
            async for chunk in request.stream():
                body += chunk
                if len(body) > self.max_size_bytes:
                    logger.warning(
                        f"Request rejected: Actual body size exceeds {self.max_size_bytes} bytes "
                        f"(path: {request.url.path}, no Content-Length header)"
                    )
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={
                            "error": "Request too large",
                            "detail": (
                                f"Request body exceeds maximum allowed size of "
                                f"{self.max_size_bytes} bytes "
                                f"({self.max_size_bytes // (1024 * 1024)}MB)"
                            ),
                            "max_size_bytes": self.max_size_bytes,
                        },
                    )

            # Store the body for consumption by the endpoint
            async def receive() -> dict[str, Any]:
                return {"type": "http.request", "body": body}

            request._receive = receive

        # Content-Length not present or within limits - continue
        return await call_next(request)


def create_request_size_limit_middleware(
    max_size_mb: int | None = None,
) -> Callable[[Any], RequestSizeLimitMiddleware]:
    """
    Factory function to create request size limit middleware with config.

    Args:
        max_size_mb: Maximum request size in MB (default: from settings)

    Returns:
        Configured middleware class
    """
    if max_size_mb is None:
        # Import here to avoid circular imports and allow testing without settings
        from src.config import get_settings

        settings = get_settings()
        max_size_mb = settings.max_request_size_mb

    def middleware_factory(app: Any) -> RequestSizeLimitMiddleware:
        return RequestSizeLimitMiddleware(app, max_size_mb=max_size_mb)

    return middleware_factory

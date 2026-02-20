"""
Security headers middleware for FastAPI application.

Adds essential security headers to all HTTP responses to protect against
common web vulnerabilities like XSS, clickjacking, MIME sniffing, etc.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware that adds security headers to all responses.

    Headers added:
    - X-Frame-Options: Prevents clickjacking attacks
    - X-Content-Type-Options: Prevents MIME sniffing
    - X-XSS-Protection: Enables browser XSS protection
    - Strict-Transport-Security: Enforces HTTPS (when enabled and using HTTPS)
    - Content-Security-Policy: Controls resource loading
    - Referrer-Policy: Controls referrer information
    - Permissions-Policy: Controls browser features

    Args:
        app: ASGI application instance
        enabled: Enable/disable middleware entirely
        hsts_enabled: Enable HSTS header (only on HTTPS)
        hsts_max_age: HSTS max age in seconds
        csp_enabled: Enable Content Security Policy header
    """

    def __init__(
        self,
        app: ASGIApp,
        enabled: bool = True,
        hsts_enabled: bool = True,
        hsts_max_age: int = 31536000,
        csp_enabled: bool = True,
        allow_unsafe_inline_styles: bool = False,
    ) -> None:
        """Initialize security headers middleware."""
        super().__init__(app)
        self.enabled = enabled
        self.hsts_enabled = hsts_enabled
        self.hsts_max_age = hsts_max_age
        self.csp_enabled = csp_enabled
        self.allow_unsafe_inline_styles = allow_unsafe_inline_styles

        if self.enabled:
            logger.info("Security headers middleware enabled")
            logger.debug(
                f"HSTS: {self.hsts_enabled}, CSP: {self.csp_enabled}, "
                f"HSTS max-age: {self.hsts_max_age}"
            )
        else:
            logger.info("Security headers middleware disabled")

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request and add security headers to response.

        Args:
            request: Incoming HTTP request
            call_next: Next middleware in chain

        Returns:
            Response with security headers added
        """
        # Process request
        response = await call_next(request)

        # Skip if middleware is disabled
        if not self.enabled:
            return response

        # Add security headers
        self._add_security_headers(request, response)

        return response

    def _add_security_headers(self, request: Request, response: Response) -> None:
        """
        Add security headers to response.

        Only adds headers if they don't already exist to avoid overriding
        headers set by specific endpoints.

        Args:
            request: HTTP request
            response: HTTP response to add headers to
        """
        # X-Frame-Options: Prevent clickjacking
        if "X-Frame-Options" not in response.headers:
            response.headers["X-Frame-Options"] = "DENY"

        # X-Content-Type-Options: Prevent MIME sniffing
        if "X-Content-Type-Options" not in response.headers:
            response.headers["X-Content-Type-Options"] = "nosniff"

        # X-XSS-Protection: Enable browser XSS protection
        if "X-XSS-Protection" not in response.headers:
            response.headers["X-XSS-Protection"] = "1; mode=block"

        # Strict-Transport-Security: Enforce HTTPS (only on HTTPS connections)
        if self.hsts_enabled and "Strict-Transport-Security" not in response.headers:
            if self._is_https_request(request):
                response.headers["Strict-Transport-Security"] = (
                    f"max-age={self.hsts_max_age}; includeSubDomains"
                )
                logger.debug("HSTS header added to HTTPS response")

        # Content-Security-Policy: Control resource loading
        if self.csp_enabled and "Content-Security-Policy" not in response.headers:
            csp_policy = self._get_csp_policy()
            response.headers["Content-Security-Policy"] = csp_policy

        # Referrer-Policy: Control referrer information
        if "Referrer-Policy" not in response.headers:
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions-Policy: Control browser features
        if "Permissions-Policy" not in response.headers:
            response.headers["Permissions-Policy"] = (
                "geolocation=(), microphone=(), camera=(), payment=()"
            )

        logger.debug(f"Security headers added to {request.method} {request.url.path}")

    def _is_https_request(self, request: Request) -> bool:
        """
        Check if request is over HTTPS.

        Checks both the request scheme and X-Forwarded-Proto header
        for proxy scenarios.

        Args:
            request: HTTP request

        Returns:
            True if request is over HTTPS, False otherwise
        """
        # Check request scheme
        if request.url.scheme == "https":
            return True

        # Check X-Forwarded-Proto header (for reverse proxy scenarios)
        forwarded_proto = request.headers.get("X-Forwarded-Proto", "").lower()
        return cast(bool, forwarded_proto == "https")

    def _get_csp_policy(self) -> str:
        """
        Get Content Security Policy string.

        Returns a strict CSP policy that:
        - Only allows resources from same origin by default
        - Allows inline styles only in dev_mode (for FastAPI docs)
        - Allows data: URIs for images (for FastAPI docs)
        - Prevents framing by any origin

        Returns:
            CSP policy string
        """
        style_src = (
            "'self' 'unsafe-inline'" if self.allow_unsafe_inline_styles else "'self'"
        )
        return (
            "default-src 'self'; "
            "script-src 'self'; "
            f"style-src {style_src}; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'"
        )

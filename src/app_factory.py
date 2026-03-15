"""
FastAPI application factory.

Creates and configures the FastAPI application with middleware,
exception handlers, and routing.
"""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from slowapi.errors import RateLimitExceeded

from .config import Settings, get_settings
from .lifecycle import lifespan
from .middleware import SecurityHeadersMiddleware
from .middleware.rate_limit import limiter, rate_limit_exceeded_handler
from .middleware.request_size_limit import RequestSizeLimitMiddleware
from .utils.error_formatter import sanitize_error_message, sanitize_validation_errors
from .utils.logger import add_context, clear_context

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """
    Create and configure FastAPI application.

    Returns:
        Configured FastAPI application instance.
    """
    # Load settings
    settings = get_settings()

    # Create FastAPI application
    # Only expose API docs in dev_mode for security (FA-09)
    app = FastAPI(
        title="Audiobookshelf to BookWyrm Sync",
        description="Automatically sync audiobook progress from Audiobookshelf to BookWyrm",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.dev_mode else None,
        redoc_url="/redoc" if settings.dev_mode else None,
        openapi_url="/openapi.json" if settings.dev_mode else None,
    )

    # Mount static files
    try:
        app.mount("/static", StaticFiles(directory="src/static"), name="static")
        logger.info("Static files mounted at /static")
    except Exception as e:
        logger.warning(f"Could not mount static files: {e}")

    # Initialize templates
    try:
        templates = Jinja2Templates(directory="src/templates")
        logger.info("Jinja2 templates initialized")
        app.state.templates = templates
    except Exception as e:
        logger.warning(f"Could not initialize templates: {e}")
        app.state.templates = None

    # Configure middleware
    _configure_middleware(app, settings)

    # Register exception handlers
    _register_exception_handlers(app)

    # Register routers
    _register_routers(app)

    return app


def _configure_middleware(app: FastAPI, settings: Settings) -> None:
    """
    Configure application middleware.

    Args:
        app: FastAPI application instance.
        settings: Application settings.
    """
    # CORS middleware
    allowed_origins = [
        origin.strip() for origin in settings.cors_allowed_origins.split(",")
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,  # Specific origins only, no wildcards
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-API-Key",
            "X-Request-ID",
        ],
    )

    # Security headers middleware
    # In dev_mode, we allow unsafe-inline for styles to support Swagger UI
    app.add_middleware(
        SecurityHeadersMiddleware,
        enabled=settings.security_headers_enabled,
        hsts_enabled=settings.hsts_enabled,
        hsts_max_age=settings.hsts_max_age,
        csp_enabled=settings.csp_enabled,
        allow_unsafe_inline_styles=settings.dev_mode,
    )

    # Request size limit middleware
    app.add_middleware(
        RequestSizeLimitMiddleware,
        max_size_mb=settings.max_request_size_mb,
    )
    logger.info(f"Request size limit: {settings.max_request_size_mb}MB")

    # Rate limiting middleware
    if settings.rate_limit_enabled:

        def _rate_limit_handler(request: Request, exc: Exception) -> Response:
            if isinstance(exc, RateLimitExceeded):
                return rate_limit_exceeded_handler(request, exc)
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"error": "Rate limit exceeded"},
            )

        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
        logger.info("Rate limiting enabled")

    # Request logging middleware
    @app.middleware("http")
    async def logging_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Request logging middleware.

        Logs all requests with request ID and timing information.

        Args:
            request: Incoming HTTP request.
            call_next: Next middleware in chain.

        Returns:
            HTTP response.
        """
        # Generate request ID
        request_id = str(uuid.uuid4())
        add_context(request_id=request_id)

        # Log request
        logger.info(
            f"Request started: {request.method} {request.url.path}",
            extra={"request_id": request_id},
        )

        try:
            # Process request
            response = await call_next(request)

            # Log response
            logger.info(
                f"Request completed: {request.method} {request.url.path} - "
                f"Status: {response.status_code}",
                extra={"request_id": request_id, "status_code": response.status_code},
            )

            # Add request ID to response headers
            response.headers["X-Request-ID"] = request_id

            return response
        except Exception:
            logger.error(
                f"Request failed: {request.method} {request.url.path}",
                extra={"request_id": request_id},
                exc_info=True,
            )
            raise
        finally:
            clear_context()


def _register_exception_handlers(app: FastAPI) -> None:
    """
    Register global exception handlers.

    Args:
        app: FastAPI application instance.
    """

    @app.exception_handler(Exception)
    async def global_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """
        Global exception handler.

        Catches unhandled exceptions and returns appropriate error responses.
        Sanitizes error messages in production to prevent information disclosure.

        Args:
            request: Request that caused the exception.
            exc: Exception that was raised.

        Returns:
            JSON error response.
        """
        # Get request ID from headers if available
        request_id = request.headers.get("X-Request-ID")

        # Sanitize error message based on environment
        sanitized_response = sanitize_error_message(
            exc=exc,
            request_path=str(request.url.path),
            request_method=request.method,
            request_id=request_id,
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=sanitized_response,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """
        Request validation exception handler.

        Handles Pydantic validation errors from request data.
        Sanitizes validation errors in production to prevent information disclosure.

        Args:
            request: Request that failed validation.
            exc: Validation exception.

        Returns:
            JSON error response with validation details.
        """
        # Log full validation errors server-side
        logger.warning(
            f"Validation error in {request.method} {request.url.path}: {exc.errors()}"
        )

        # Sanitize validation errors
        sanitized_errors = sanitize_validation_errors(list(exc.errors()))

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": "Validation error",
                "details": sanitized_errors,
                "path": str(request.url.path),
            },
        )


def _register_routers(app: FastAPI) -> None:
    """
    Register API routers.

    Args:
        app: FastAPI application instance.
    """
    from src.api import (
        book_create_router,
        book_utils_router,
        dashboard_router,
        health_router,
        mappings_router,
        users_router,
    )

    app.include_router(health_router)
    app.include_router(mappings_router)
    app.include_router(users_router)
    app.include_router(book_utils_router)
    app.include_router(book_create_router)
    app.include_router(dashboard_router)

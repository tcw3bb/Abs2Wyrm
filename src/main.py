"""
FastAPI application entry point.

Initializes the sync service with middleware, routing, and lifecycle management.
"""

import logging
import os
import traceback
import uuid
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from .api import health_router, mappings_router, users_router, book_utils_router
from .auth.dependencies import get_current_user
from .middleware.rate_limit import limiter, rate_limit_exceeded_handler
from .monitoring.health import HealthChecker
from .monitoring.metrics import start_metrics_server
from .utils.logger import add_context, clear_context, setup_logging
from .utils.error_formatter import sanitize_error_message, sanitize_validation_errors
from .utils.config_validator import validate_and_log_errors

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan context manager.

    Handles startup and shutdown tasks.

    Args:
        app: FastAPI application instance.

    Yields:
        None during application runtime.
    """
    # Startup
    logger.info("Starting Audiobookshelf to BookWyrm sync service")

    # Initialize logging
    log_level = os.getenv("LOG_LEVEL", "INFO")
    log_file = os.getenv("LOG_FILE", "/data/logs/sync.log")
    log_max_bytes = int(os.getenv("LOG_MAX_BYTES", "10485760"))
    log_backup_count = int(os.getenv("LOG_BACKUP_COUNT", "5"))
    json_format = os.getenv("LOG_JSON_FORMAT", "false").lower() == "true"

    setup_logging(
        log_level=log_level,
        log_file=log_file if log_file else None,
        log_max_bytes=log_max_bytes,
        log_backup_count=log_backup_count,
        json_format=json_format,
    )

    logger.info("Logging configured successfully")

    # Validate configuration
    try:
        from .config import get_settings

        settings = get_settings()
        validate_and_log_errors(settings, fail_on_error=not settings.dev_mode)
        logger.info("Configuration validation completed")
    except Exception as e:
        logger.error(f"Configuration validation failed: {e}")
        if not os.getenv("DEV_MODE", "false").lower() == "true":
            raise

    # Initialize database
    try:
        from .database import session as db_session

        logger.info("Initializing database")
        await db_session.init_db()
        logger.info("Database initialized successfully")

        # Initialize health checker
        app.state.health_checker = HealthChecker(db_session.get_db)
        logger.info("Health checker initialized")
    except ImportError:
        logger.warning("Database module not available - skipping initialization")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        logger.error(traceback.format_exc())

    # Start Prometheus metrics server
    try:
        metrics_enabled = os.getenv("METRICS_ENABLED", "true").lower() == "true"
        if metrics_enabled:
            metrics_port = int(os.getenv("METRICS_PORT", "9090"))
            start_metrics_server(metrics_port)
    except Exception as e:
        logger.error(f"Failed to start metrics server: {e}")
        logger.error(traceback.format_exc())

    # Store config in app state for health checks
    bookwyrm_domain = os.getenv("BOOKWYRM_DOMAIN")
    if bookwyrm_domain:
        bookwyrm_protocol = os.getenv("BOOKWYRM_PROTOCOL", "https")
        app.state.bookwyrm_url = f"{bookwyrm_protocol}://{bookwyrm_domain}"
    else:
        app.state.bookwyrm_url = None

    # Start background worker
    worker_enabled = os.getenv("WORKER_ENABLED", "true").lower() == "true"
    if worker_enabled:
        try:
            from .worker import SyncWorker
            from .database.session import get_db

            logger.info("Starting background worker")
            worker = SyncWorker(get_db)
            await worker.start()
            app.state.worker = worker
            logger.info("Background worker started successfully")
        except Exception as e:
            logger.error(f"Failed to start background worker: {e}")
            logger.error(traceback.format_exc())
    else:
        logger.info("Background worker disabled via WORKER_ENABLED=false")

    logger.info("Application startup complete")

    yield

    # Shutdown
    logger.info("Shutting down application")

    # Stop background worker
    if hasattr(app.state, "worker"):
        try:
            logger.info("Stopping background worker")
            await app.state.worker.stop()
            logger.info("Background worker stopped")
        except Exception as e:
            logger.error(f"Error stopping background worker: {e}")

    logger.info("Application shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="Audiobookshelf to BookWyrm Sync",
    description="Automatically sync audiobook progress from Audiobookshelf to BookWyrm",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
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
except Exception as e:
    logger.warning(f"Could not initialize templates: {e}")
    templates = None


# CORS middleware - Load settings at app startup
from .config import get_settings

settings = get_settings()

# Parse allowed origins from configuration
allowed_origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,  # Specific origins only, no wildcards
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Request-ID"],
)

# Security headers middleware
from .middleware import SecurityHeadersMiddleware

app.add_middleware(
    SecurityHeadersMiddleware,
    enabled=settings.security_headers_enabled,
    hsts_enabled=settings.hsts_enabled,
    hsts_max_age=settings.hsts_max_age,
    csp_enabled=settings.csp_enabled,
)

# Request size limit middleware
from .middleware.request_size_limit import RequestSizeLimitMiddleware

app.add_middleware(
    RequestSizeLimitMiddleware,
    max_size_mb=settings.max_request_size_mb,
)
logger.info(f"Request size limit: {settings.max_request_size_mb}MB")

# Rate limiting middleware
if settings.rate_limit_enabled:
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    logger.info("Rate limiting enabled")

# Authentication is applied per-endpoint via Depends(get_current_user)
# Public endpoints: /, /health, /status, /docs, /redoc, /openapi.json, POST /api/users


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
    except Exception as e:
        logger.error(
            f"Request failed: {request.method} {request.url.path} - Error: {str(e)}",
            extra={"request_id": request_id},
            exc_info=True,
        )
        raise
    finally:
        clear_context()


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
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
    sanitized_errors = sanitize_validation_errors(exc.errors())

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "Validation error",
            "details": sanitized_errors,
            "path": str(request.url.path),
        },
    )


# Register routers
app.include_router(health_router)
app.include_router(mappings_router)
app.include_router(users_router)
app.include_router(book_utils_router)


# Root endpoint
@app.get("/")
async def root(request: Request) -> dict[str, str]:
    """
    Root endpoint.

    Returns:
        API information.
    """
    return {
        "name": "Audiobookshelf to BookWyrm Sync",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
        "status": "/status",
    }


# Mapping UI endpoint
@app.get("/mappings")
async def mappings_ui(request: Request):
    """
    Serve the mappings management UI.

    Returns:
        HTML page for managing book mappings.
    """
    if templates is None:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": "Templates not available"}
        )
    
    try:
        return templates.TemplateResponse("mappings.html", {"request": request})
    except Exception as e:
        logger.error(f"Error rendering template: {e}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": "Failed to render template"}
        )

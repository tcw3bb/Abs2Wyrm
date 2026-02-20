"""
Application lifecycle management.

Handles startup and shutdown tasks including database initialization,
worker management, and monitoring setup.
"""

import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .monitoring.health import HealthChecker
from .monitoring.metrics import start_metrics_server
from .utils.alerting import cleanup_alerter, init_alerter
from .utils.config_validator import validate_and_log_errors
from .utils.logger import setup_logging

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
    log_file = os.getenv("LOG_FILE", "./data/logs/sync.log")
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
    from .config import get_settings

    settings = get_settings()  # Always load settings first

    # Warn if DEV_MODE is enabled
    if settings.dev_mode:
        logger.warning("=" * 80)
        logger.warning(
            "DEV_MODE IS ENABLED - Raw exception messages will be returned in HTTP responses!"
        )
        logger.warning(
            "This setting MUST NEVER be enabled in production or staging environments."
        )
        logger.warning(
            "Sensitive data (database URLs, file paths, credentials) may be exposed to clients."
        )
        logger.warning("=" * 80)

    try:
        validate_and_log_errors(settings, fail_on_error=not settings.dev_mode)
        logger.info("Configuration validation completed")
    except Exception as e:
        logger.error(f"Configuration validation failed: {e}")
        if not os.getenv("DEV_MODE", "false").lower() == "true":
            raise

    # Initialize ntfy alerter
    try:
        init_alerter(settings)
        logger.info("Alerter initialized")
    except Exception as e:
        logger.warning(f"Failed to initialize alerter: {e}")

    # Initialize database
    try:
        from .database import session as db_session

        logger.info("Initializing database")
        await db_session.init_db()
        logger.info("Database initialized successfully")

        # Create default user if configured
        try:
            from .bootstrap import create_default_user_if_needed
            from .database.session import get_db_context

            async with get_db_context() as session:
                await create_default_user_if_needed(session, settings)
        except Exception as e:
            logger.error(f"Failed to create default user: {e}")
            # Don't fail startup if default user creation fails

        # Initialize health checker
        app.state.health_checker = HealthChecker(db_session.get_db)
        logger.info("Health checker initialized")
    except ImportError:
        logger.warning("Database module not available - skipping initialization")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}", exc_info=True)

    # Start Prometheus metrics server
    try:
        metrics_enabled = os.getenv("METRICS_ENABLED", "true").lower() == "true"
        if metrics_enabled:
            metrics_port = int(os.getenv("METRICS_PORT", "9090"))
            start_metrics_server(metrics_port)
    except Exception as e:
        logger.error(f"Failed to start metrics server: {e}", exc_info=True)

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
            from .database.session import get_db_context
            from .worker import SyncWorker

            logger.info("Starting background worker")
            worker = SyncWorker(get_db_context)
            await worker.start()
            app.state.worker = worker
            logger.info("Background worker started successfully")
        except Exception as e:
            logger.error(f"Failed to start background worker: {e}", exc_info=True)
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

    try:
        await cleanup_alerter()
        logger.info("Alerter shutdown complete")
    except Exception as e:
        logger.warning(f"Error during alerter cleanup: {e}")

    logger.info("Application shutdown complete")

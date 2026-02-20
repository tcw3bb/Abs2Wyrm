"""
Health check and status endpoints.

Provides health checks, detailed service status information,
and Prometheus metrics endpoints for production monitoring.
"""

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from src.auth.dependencies import require_scope
from src.monitoring.metrics import get_metrics_content

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check response model."""

    status: str
    timestamp: str


class StatusResponse(BaseModel):
    """Detailed status response model."""

    status: str
    timestamp: str
    version: str
    database: dict[str, Any]
    uptime_seconds: float | None = None


class ReadinessResponse(BaseModel):
    """Readiness check response model."""

    status: str
    checks: dict[str, Any]


# Track service start time
_start_time = datetime.utcnow()


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """
    Minimal health check - returns 200 if service is running.

    Use this for basic liveness probes.

    Returns:
        HealthResponse with status and timestamp.

    Example:
        GET /health
        {"status": "ok", "timestamp": "2026-02-09T23:45:00Z"}
    """
    return HealthResponse(
        status="ok",
        timestamp=datetime.utcnow().isoformat() + "Z",
    )


@router.get("/health/live")
async def liveness_check() -> dict[str, str]:
    """
    Liveness check - is the application running?

    Returns 200 if not deadlocked, 503 otherwise.

    Returns:
        Status dictionary.

    Example:
        GET /health/live
        {"status": "live"}
    """
    return {"status": "live"}


@router.get("/health/ready", response_model=ReadinessResponse)
async def readiness_check(request: Request) -> ReadinessResponse | Response:
    """
    Readiness check - is the application ready to serve traffic?

    Returns 200 if all dependencies are healthy, 503 otherwise.

    Args:
        request: FastAPI request object.

    Returns:
        ReadinessResponse with detailed health check results.

    Example:
        GET /health/ready
        {
            "status": "healthy",
            "checks": {
                "database": {"status": "healthy", "message": "Database connected"},
                "websocket": {"status": "degraded", "message": "No active connections"}
            }
        }
    """
    # Get health checker from app state (if available)
    health_checker = getattr(request.app.state, "health_checker", None)

    if not health_checker:
        # Fallback to basic database check
        from sqlalchemy import text

        from src.database import session as db_session

        try:
            async with db_session.get_db_context() as session:
                await session.execute(text("SELECT 1"))
                return ReadinessResponse(
                    status="healthy",
                    checks={
                        "database": {
                            "status": "healthy",
                            "message": "Database connected",
                        }
                    },
                )
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return Response(
                content='{"status": "unhealthy", "checks": {"database": {"status": "unhealthy", "message": "Database error"}}}',
                status_code=503,
                media_type="application/json",
            )

    # Get worker and config from app state (if available)
    worker = getattr(request.app.state, "worker", None)
    bookwyrm_url = getattr(request.app.state, "bookwyrm_url", None)

    # Perform full health check
    result = await health_checker.perform_full_check(
        worker=worker, bookwyrm_url=bookwyrm_url
    )

    # Return 503 if unhealthy
    if result["status"] != "healthy":
        return Response(
            content=ReadinessResponse(**result).model_dump_json(),
            status_code=503,
            media_type="application/json",
        )

    return ReadinessResponse(**result)


@router.get("/metrics", dependencies=[Depends(require_scope("admin"))])
async def metrics() -> Response:
    """
    Prometheus metrics endpoint.

    Returns metrics in Prometheus text format.

    Returns:
        Response with Prometheus metrics.

    Example:
        GET /metrics
        # HELP sync_attempts_total Total sync attempts
        # TYPE sync_attempts_total counter
        sync_attempts_total{status="success",user_id="1"} 42.0
    """
    content, content_type = get_metrics_content()
    return Response(content=content, media_type=content_type)


@router.get("/status", response_model=StatusResponse)
async def status_check() -> StatusResponse:
    """
    Detailed status check endpoint.

    Includes database connection check, version info, and uptime.

    Returns:
        StatusResponse with detailed service information.

    Raises:
        HTTPException: If critical services are unavailable.

    Example:
        GET /status
        {
            "status": "healthy",
            "timestamp": "2026-02-09T23:45:00Z",
            "version": "0.1.0",
            "database": {"connected": true, "status": "ok"},
            "uptime_seconds": 3600.5
        }
    """
    current_time = datetime.utcnow()
    uptime = (current_time - _start_time).total_seconds()

    # Check database connection
    db_status = await _check_database()

    # Determine overall status
    overall_status = "healthy" if db_status["connected"] else "degraded"

    return StatusResponse(
        status=overall_status,
        timestamp=current_time.isoformat() + "Z",
        version="0.1.0",
        database=db_status,
        uptime_seconds=uptime,
    )


async def _check_database() -> dict[str, Any]:
    """
    Check database connection.

    Returns:
        Dictionary with connection status and details.
    """
    try:
        # Import here to avoid circular dependency
        # This will be updated once database session is available
        from sqlalchemy import text

        from src.database import session as db_session

        # Try to get a database session
        async with db_session.get_db_context() as session:
            # Execute a simple query to check connection
            await session.execute(text("SELECT 1"))
            return {
                "connected": True,
                "status": "ok",
            }
    except ImportError:
        # Database module not yet available
        logger.warning("Database module not available yet")
        return {
            "connected": False,
            "status": "not_initialized",
            "error": "Database module not initialized",
        }
    except Exception as e:
        logger.error(f"Database health check failed: {e}", exc_info=True)
        return {
            "connected": False,
            "status": "error",
            "error": "database_unavailable",
        }

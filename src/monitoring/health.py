"""
Health check logic for monitoring service dependencies.

Performs checks on database connectivity, external services,
and WebSocket connections to determine overall service health.
"""

import asyncio
import logging
from typing import Any, Callable, Optional

import aiohttp
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class HealthStatus:
    """Health status constants."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


class HealthChecker:
    """Performs health checks on service dependencies."""

    def __init__(
        self,
        db_session_factory: Callable[[], AsyncSession],
        timeout: float = 5.0,
    ):
        """
        Initialize health checker.

        Args:
            db_session_factory: Factory function to create database sessions.
            timeout: Timeout for health checks in seconds (default 5.0).
        """
        self.db_session_factory = db_session_factory
        self.timeout = timeout

    async def check_database(self) -> dict[str, Any]:
        """
        Check database connectivity.

        Returns:
            Dictionary with status and message.
        """
        try:
            async with asyncio.timeout(self.timeout):
                async with self.db_session_factory() as session:
                    result = await session.execute(text("SELECT 1"))
                    result.scalar_one()
                    return {
                        "status": HealthStatus.HEALTHY,
                        "message": "Database connected",
                    }
        except asyncio.TimeoutError:
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": "Database timeout",
            }
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Database error: {str(e)}",
            }

    async def check_external_service(self, url: str, name: str) -> dict[str, Any]:
        """
        Check external service reachability (HEAD request).

        Args:
            url: Service URL to check.
            name: Service name for logging.

        Returns:
            Dictionary with status and message.
        """
        try:
            async with asyncio.timeout(self.timeout):
                async with aiohttp.ClientSession() as session:
                    async with session.head(url, allow_redirects=True) as response:
                        if response.status < 500:
                            return {
                                "status": HealthStatus.HEALTHY,
                                "message": f"{name} reachable",
                            }
                        else:
                            return {
                                "status": HealthStatus.DEGRADED,
                                "message": f"{name} returned {response.status}",
                            }
        except asyncio.TimeoutError:
            return {
                "status": HealthStatus.DEGRADED,
                "message": f"{name} timeout",
            }
        except Exception as e:
            logger.debug(f"{name} health check failed: {e}")
            return {
                "status": HealthStatus.DEGRADED,
                "message": f"{name} unreachable: {str(e)}",
            }

    async def check_websocket_connections(
        self, worker: Optional[Any] = None
    ) -> dict[str, Any]:
        """
        Check WebSocket connections status.

        Args:
            worker: Worker instance with connections attribute (optional).

        Returns:
            Dictionary with status and message.
        """
        try:
            if not worker:
                return {
                    "status": HealthStatus.DEGRADED,
                    "message": "Worker not available",
                }

            if not hasattr(worker, "connections"):
                return {
                    "status": HealthStatus.DEGRADED,
                    "message": "Worker not initialized",
                }

            connection_count = len(worker.connections)
            if connection_count > 0:
                return {
                    "status": HealthStatus.HEALTHY,
                    "message": f"{connection_count} active connections",
                }
            else:
                return {
                    "status": HealthStatus.DEGRADED,
                    "message": "No active WebSocket connections",
                }
        except Exception as e:
            logger.error(f"WebSocket health check failed: {e}")
            return {
                "status": HealthStatus.UNHEALTHY,
                "message": f"Error checking connections: {str(e)}",
            }

    async def perform_full_check(
        self,
        worker: Optional[Any] = None,
        bookwyrm_url: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Perform all health checks.

        Args:
            worker: Worker instance for WebSocket check (optional).
            bookwyrm_url: BookWyrm instance URL (optional).

        Returns:
            Dictionary with overall status and individual check results.
        """
        checks = {}

        # Database check (always run)
        checks["database"] = await self.check_database()

        # WebSocket connections check (if worker provided)
        if worker:
            checks["websocket"] = await self.check_websocket_connections(worker)

        # BookWyrm check (if URL provided)
        if bookwyrm_url:
            checks["bookwyrm"] = await self.check_external_service(
                bookwyrm_url, "BookWyrm"
            )

        # Determine overall status
        statuses = [check["status"] for check in checks.values()]
        if all(s == HealthStatus.HEALTHY for s in statuses):
            overall_status = HealthStatus.HEALTHY
        elif any(s == HealthStatus.UNHEALTHY for s in statuses):
            overall_status = HealthStatus.UNHEALTHY
        else:
            overall_status = HealthStatus.DEGRADED

        return {"status": overall_status, "checks": checks}

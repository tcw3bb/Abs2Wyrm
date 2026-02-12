"""
Prometheus metrics definitions and instrumentation helpers.

Provides metrics for tracking sync operations, WebSocket events,
and circuit breaker states for production monitoring.
"""

import logging
from typing import Optional

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    start_http_server,
)

logger = logging.getLogger(__name__)


# Counters
sync_attempts_total = Counter(
    "sync_attempts_total",
    "Total sync attempts",
    ["user_id", "status"],  # status: success|failure
)

websocket_events_total = Counter(
    "websocket_events_total",
    "Total WebSocket events received",
    ["user_id", "event_type"],
)

# Histograms
sync_duration_seconds = Histogram(
    "sync_duration_seconds",
    "Time spent syncing progress",
    ["user_id"],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0],
)

# Gauges
active_websocket_connections = Gauge(
    "active_websocket_connections", "Number of active WebSocket connections"
)

circuit_breaker_state = Gauge(
    "circuit_breaker_state",
    "Circuit breaker state (0=closed, 1=half_open, 2=open)",
    ["user_id"],
)


def start_metrics_server(port: int = 9090) -> None:
    """
    Start Prometheus metrics HTTP server.

    Args:
        port: Port to listen on (default 9090).

    Raises:
        OSError: If port is already in use.
    """
    try:
        start_http_server(port)
        logger.info(f"Prometheus metrics server started on port {port}")
    except OSError as e:
        if "Address already in use" in str(e):
            logger.warning(
                f"Metrics server port {port} already in use - skipping startup"
            )
        else:
            logger.error(f"Failed to start metrics server: {e}")
            raise
    except Exception as e:
        logger.error(f"Failed to start metrics server: {e}")
        raise


class MetricsInstrumentor:
    """Helper class for instrumenting code with metrics."""

    @staticmethod
    def track_sync_attempt(user_id: int, success: bool) -> None:
        """
        Track a sync attempt.

        Args:
            user_id: User ID.
            success: Whether sync was successful.
        """
        status = "success" if success else "failure"
        sync_attempts_total.labels(user_id=str(user_id), status=status).inc()

    @staticmethod
    def track_websocket_event(user_id: int, event_type: str) -> None:
        """
        Track a WebSocket event.

        Args:
            user_id: User ID.
            event_type: Type of WebSocket event.
        """
        websocket_events_total.labels(
            user_id=str(user_id), event_type=event_type
        ).inc()

    @staticmethod
    def observe_sync_duration(user_id: int, duration: float) -> None:
        """
        Record sync duration.

        Args:
            user_id: User ID.
            duration: Sync duration in seconds.
        """
        sync_duration_seconds.labels(user_id=str(user_id)).observe(duration)

    @staticmethod
    def set_active_connections(count: int) -> None:
        """
        Update active WebSocket connection count.

        Args:
            count: Number of active connections.
        """
        active_websocket_connections.set(count)

    @staticmethod
    def set_circuit_breaker_state(user_id: int, state_name: str) -> None:
        """
        Update circuit breaker state.

        Args:
            user_id: User ID.
            state_name: State name (closed, half_open, or open).
        """
        state_map = {"closed": 0, "half_open": 1, "open": 2}
        state_value = state_map.get(state_name.lower(), 0)
        circuit_breaker_state.labels(user_id=str(user_id)).set(state_value)


def get_metrics_content() -> tuple[bytes, str]:
    """
    Get Prometheus metrics in text format.

    Returns:
        Tuple of (metrics content bytes, content type string).
    """
    return generate_latest(), CONTENT_TYPE_LATEST

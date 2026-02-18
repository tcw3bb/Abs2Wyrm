"""
ntfy.sh alert integration for operational notifications.

Provides comprehensive alerting system for authentication failures,
sync errors, connection timeouts, and security events. Designed to be
resilient - alerts are logged even if ntfy service is down.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from enum import Enum

import aiohttp

from src.config.settings import Settings

logger = logging.getLogger(__name__)


class AlertLevel(Enum):
    """Alert priority levels mapped to ntfy priorities."""

    INFO = "default"
    WARNING = "high"
    CRITICAL = "urgent"


class AlerterError(Exception):
    """Base exception for alerting errors."""


class RateLimitTracker:
    """
    Track alert rate limits to prevent spam.

    Implements simple sliding window rate limiting per alert type.
    """

    def __init__(self, max_alerts_per_hour: int = 10):
        """
        Initialize rate limit tracker.

        Args:
            max_alerts_per_hour: Maximum alerts per alert type per hour.
        """
        self.max_alerts_per_hour = max_alerts_per_hour
        self._alert_timestamps: dict[str, list[datetime]] = {}
        self._lock = asyncio.Lock()

    async def check_rate_limit(self, alert_key: str) -> bool:
        """
        Check if alert is within rate limits.

        Args:
            alert_key: Unique identifier for alert type (e.g., "auth_failure").

        Returns:
            True if alert can be sent, False if rate limited.
        """
        async with self._lock:
            now = datetime.utcnow()
            cutoff = now - timedelta(hours=1)

            # Clean up old timestamps
            if alert_key in self._alert_timestamps:
                self._alert_timestamps[alert_key] = [
                    ts for ts in self._alert_timestamps[alert_key] if ts > cutoff
                ]
            else:
                self._alert_timestamps[alert_key] = []

            # Check rate limit
            if len(self._alert_timestamps[alert_key]) >= self.max_alerts_per_hour:
                logger.warning(
                    f"Rate limit exceeded for alert type: {alert_key} "
                    f"({len(self._alert_timestamps[alert_key])} in last hour)"
                )
                return False

            # Record timestamp
            self._alert_timestamps[alert_key].append(now)
            return True


class Alerter:
    """
    Send operational alerts to ntfy.sh.

    Handles authentication failures, sync errors, connection timeouts,
    and security events. Includes retry logic, rate limiting, and
    graceful degradation if ntfy is unavailable.
    """

    def __init__(
        self,
        settings: Settings,
        max_retry_attempts: int = 3,
        retry_base_delay: float = 1.0,
        rate_limit_per_hour: int = 10,
    ):
        """
        Initialize alerter.

        Args:
            settings: Application settings with ntfy configuration.
            max_retry_attempts: Maximum retry attempts for failed requests.
            retry_base_delay: Base delay in seconds for exponential backoff.
            rate_limit_per_hour: Maximum alerts per type per hour.
        """
        self.settings = settings
        self.max_retry_attempts = max_retry_attempts
        self.retry_base_delay = retry_base_delay
        self.rate_limiter = RateLimitTracker(max_alerts_per_hour=rate_limit_per_hour)
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """
        Get or create aiohttp session.

        Returns:
            Active aiohttp ClientSession.
        """
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=10)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        """Close aiohttp session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def send_alert(
        self,
        title: str,
        message: str,
        level: AlertLevel = AlertLevel.INFO,
        tags: list[str] | None = None,
        alert_key: str | None = None,
    ) -> bool:
        """
        Send alert to ntfy if enabled.

        Always logs the alert even if ntfy is disabled or fails.
        Includes retry logic with exponential backoff.

        Args:
            title: Alert title (max 100 chars recommended).
            message: Alert message body.
            level: Alert priority level.
            tags: Optional list of tags for filtering.
            alert_key: Unique key for rate limiting (default: title).

        Returns:
            True if alert sent successfully, False if disabled or failed.

        Example:
            await alerter.send_alert(
                title="Sync Failed",
                message="Failed to sync 'Book Title' for user 123",
                level=AlertLevel.WARNING,
                tags=["sync", "error"],
            )
        """
        # Always log the alert
        log_level = logging.INFO
        if level == AlertLevel.WARNING:
            log_level = logging.WARNING
        elif level == AlertLevel.CRITICAL:
            log_level = logging.ERROR

        logger.log(
            log_level,
            f"ALERT [{level.name}] {title}: {message}",
            extra={"tags": tags or []},
        )

        # Check if ntfy is enabled
        if not self.settings.ntfy_enabled:
            logger.debug("ntfy alerts disabled, skipping notification")
            return False

        # Validate configuration
        if not self.settings.ntfy_topic:
            logger.error("ntfy_enabled=True but ntfy_topic is empty")
            return False

        # Check rate limit
        rate_limit_key = alert_key or title
        if not await self.rate_limiter.check_rate_limit(rate_limit_key):
            return False

        # Construct ntfy URL
        ntfy_url = f"{self.settings.ntfy_server_url}/{self.settings.ntfy_topic}"

        # Build headers
        headers: dict[str, str] = {
            "Title": title[:100],  # ntfy limit is 100 chars
            "Priority": level.value,
        }

        if tags:
            headers["Tags"] = ",".join(tags)

        if self.settings.ntfy_token:
            headers["Authorization"] = f"Bearer {self.settings.ntfy_token}"

        # Retry loop with exponential backoff
        last_error: Exception | None = None
        for attempt in range(self.max_retry_attempts):
            try:
                session = await self._get_session()
                async with session.post(
                    ntfy_url,
                    data=message.encode("utf-8"),
                    headers=headers,
                ) as response:
                    if response.status == 200:
                        logger.debug(f"Alert sent successfully: {title}")
                        return True
                    error_body = await response.text()
                    logger.warning(
                        f"ntfy returned status {response.status}: {error_body}"
                    )
                    # Don't retry on client errors (4xx)
                    if 400 <= response.status < 500:
                        return False
                    # Retry on server errors (5xx)
                    last_error = AlerterError(
                        f"Server error: {response.status} {error_body}"
                    )

            except TimeoutError as e:
                last_error = e
                logger.warning(f"ntfy request timeout (attempt {attempt + 1})")
            except aiohttp.ClientError as e:
                last_error = e
                logger.warning(f"ntfy request failed (attempt {attempt + 1}): {e}")
            except Exception as e:
                last_error = e
                logger.error(f"Unexpected error sending alert: {e}", exc_info=True)
                return False

            # Exponential backoff
            if attempt < self.max_retry_attempts - 1:
                delay = self.retry_base_delay * (2**attempt)
                await asyncio.sleep(delay)

        # All retries failed
        logger.error(
            f"Failed to send alert after {self.max_retry_attempts} attempts: {last_error}"
        )
        return False

    async def alert_auth_failure(
        self, username: str, reason: str, service: str = "BookWyrm"
    ) -> bool:
        """
        Alert on authentication failure.

        Args:
            username: Username that failed to authenticate.
            reason: Reason for failure (e.g., "Invalid credentials").
            service: Service name (default: "BookWyrm").

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_auth_failure(
                username="john.doe",
                reason="Invalid password",
            )
        """
        return await self.send_alert(
            title=f"Authentication Failure: {service}",
            message=f"User '{username}' failed to authenticate: {reason}",
            level=AlertLevel.WARNING,
            tags=["auth", "failure", service.lower()],
            alert_key=f"auth_failure_{username}",
        )

    async def alert_sync_failure(
        self, user_id: int, book_title: str, error: str
    ) -> bool:
        """
        Alert on sync failure.

        Args:
            user_id: User ID experiencing sync failure.
            book_title: Title of book that failed to sync.
            error: Error message describing failure.

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_sync_failure(
                user_id=123,
                book_title="The Great Gatsby",
                error="Connection timeout",
            )
        """
        return await self.send_alert(
            title="Sync Failure",
            message=f"Failed to sync '{book_title}' for user {user_id}: {error}",
            level=AlertLevel.WARNING,
            tags=["sync", "failure"],
            alert_key=f"sync_failure_{user_id}",
        )

    async def alert_connection_failure(
        self, service: str, duration_minutes: int, details: str = ""
    ) -> bool:
        """
        Alert on prolonged connection failure.

        Args:
            service: Service name (e.g., "Audiobookshelf", "BookWyrm").
            duration_minutes: How long the connection has been down.
            details: Additional details about the failure.

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_connection_failure(
                service="Audiobookshelf",
                duration_minutes=45,
                details="Connection timeout after 30s",
            )
        """
        message = (
            f"Service '{service}' has been unreachable for {duration_minutes} minutes."
        )
        if details:
            message += f" Details: {details}"

        return await self.send_alert(
            title=f"Service Unreachable: {service}",
            message=message,
            level=AlertLevel.CRITICAL,
            tags=["connection", "failure", service.lower()],
            alert_key=f"connection_failure_{service}",
        )

    async def alert_security_event(self, event: str, details: str) -> bool:
        """
        Alert on security events.

        Args:
            event: Short description of security event.
            details: Detailed information about the event.

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_security_event(
                event="Unauthorized Access Attempt",
                details="IP 192.168.1.100 attempted to access admin endpoint without token",
            )
        """
        return await self.send_alert(
            title=f"Security Event: {event}",
            message=details,
            level=AlertLevel.CRITICAL,
            tags=["security", "alert"],
            alert_key=f"security_{event}",
        )

    async def alert_threshold_exceeded(
        self,
        metric_name: str,
        current_value: int | float,
        threshold: int | float,
        details: str = "",
    ) -> bool:
        """
        Alert when a metric exceeds a threshold.

        Generic alert for when monitored metrics cross thresholds.

        Args:
            metric_name: Name of the metric (e.g., "Auth Failures").
            current_value: Current value of the metric.
            threshold: Threshold that was exceeded.
            details: Additional context.

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_threshold_exceeded(
                metric_name="Consecutive Auth Failures",
                current_value=10,
                threshold=5,
                details="User 'john.doe' has failed authentication 10 times",
            )
        """
        message = (
            f"Metric '{metric_name}' exceeded threshold: "
            f"{current_value} > {threshold}"
        )
        if details:
            message += f"\n\nDetails: {details}"

        return await self.send_alert(
            title=f"Threshold Exceeded: {metric_name}",
            message=message,
            level=AlertLevel.WARNING,
            tags=["threshold", "metric"],
            alert_key=f"threshold_{metric_name}",
        )

    async def alert_service_started(self, service_name: str = "Abs2Wyrm") -> bool:
        """
        Alert when service starts successfully.

        Args:
            service_name: Name of the service.

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_service_started()
        """
        return await self.send_alert(
            title=f"{service_name} Started",
            message=f"{service_name} sync service has started successfully",
            level=AlertLevel.INFO,
            tags=["service", "startup"],
            alert_key="service_started",
        )

    async def alert_service_stopped(
        self, service_name: str = "Abs2Wyrm", reason: str = ""
    ) -> bool:
        """
        Alert when service stops.

        Args:
            service_name: Name of the service.
            reason: Reason for shutdown (if available).

        Returns:
            True if alert sent successfully.

        Example:
            await alerter.alert_service_stopped(reason="User initiated shutdown")
        """
        message = f"{service_name} sync service has stopped"
        if reason:
            message += f": {reason}"

        return await self.send_alert(
            title=f"{service_name} Stopped",
            message=message,
            level=AlertLevel.WARNING,
            tags=["service", "shutdown"],
            alert_key="service_stopped",
        )


# Global alerter instance (initialized in main.py or lifespan)
_alerter: Alerter | None = None


def init_alerter(settings: Settings) -> Alerter:
    """
    Initialize global alerter instance.

    Args:
        settings: Application settings.

    Returns:
        Initialized Alerter instance.
    """
    global _alerter
    _alerter = Alerter(settings)
    return _alerter


def get_alerter() -> Alerter:
    """
    Get global alerter instance.

    Returns:
        Global Alerter instance.

    Raises:
        RuntimeError: If alerter not initialized.
    """
    if _alerter is None:
        raise RuntimeError("Alerter not initialized. Call init_alerter() first.")
    return _alerter


async def cleanup_alerter() -> None:
    """Close global alerter instance."""
    global _alerter
    if _alerter is not None:
        await _alerter.close()
        _alerter = None

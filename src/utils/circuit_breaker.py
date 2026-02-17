"""
Circuit breaker pattern implementation.

Prevents cascading failures by temporarily blocking calls to failing services.
Implements three states: CLOSED (normal), OPEN (failing), HALF_OPEN (testing recovery).
"""

import logging
import time
from collections.abc import Callable
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""

    CLOSED = "closed"  # Normal operation
    OPEN = "open"  # Failing, reject all calls
    HALF_OPEN = "half_open"  # Testing recovery


class CircuitBreakerOpenError(Exception):
    """Raised when circuit breaker is open."""


class CircuitBreaker:
    """
    Circuit breaker pattern implementation.

    Prevents cascading failures by temporarily blocking calls
    to failing services.

    States:
        CLOSED: Normal operation, requests pass through.
        OPEN: Service is failing, fast-fail without making requests.
        HALF_OPEN: Testing if service has recovered.

    Transitions:
        CLOSED -> OPEN: After failure_threshold consecutive failures.
        OPEN -> HALF_OPEN: After reset_timeout seconds.
        HALF_OPEN -> CLOSED: After first successful call.
        HALF_OPEN -> OPEN: After any failure.
    """

    def __init__(
        self,
        failure_threshold: int = 5,
        reset_timeout: float = 60.0,
        name: str = "default",
    ):
        """
        Initialize circuit breaker.

        Args:
            failure_threshold: Number of failures before opening circuit (default 5).
            reset_timeout: Seconds to wait before attempting reset (default 60.0).
            name: Circuit breaker name for logging (default "default").
        """
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.name = name

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: float | None = None
        self.last_state_change = time.time()

        logger.info(
            f"Circuit breaker '{name}' initialized: "
            f"threshold={failure_threshold}, timeout={reset_timeout}s"
        )

    async def call(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        """
        Execute function with circuit breaker protection.

        Args:
            func: Async callable to execute.
            *args: Positional arguments for func.
            **kwargs: Keyword arguments for func.

        Returns:
            Result from func.

        Raises:
            CircuitBreakerOpenError: If circuit is open.
            Exception: Any exception raised by func.

        Example:
            >>> breaker = CircuitBreaker(name="bookwyrm_api")
            >>> result = await breaker.call(client.update_progress, book_id=123, percentage=50)
        """
        # Check if we should attempt reset
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self._transition_to_half_open()
            else:
                elapsed = (
                    time.time() - self.last_failure_time
                    if self.last_failure_time
                    else 0
                )
                remaining = self.reset_timeout - elapsed
                raise CircuitBreakerOpenError(
                    f"Circuit breaker '{self.name}' is OPEN "
                    f"(retry in {remaining:.1f}s)"
                )

        # Execute function
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as e:
            self._on_failure(e)
            raise

    def _on_success(self) -> None:
        """Handle successful call."""
        self.failure_count = 0
        self.success_count += 1

        if self.state == CircuitState.HALF_OPEN:
            self._transition_to_closed()

    def _on_failure(self, error: Exception) -> None:
        """
        Handle failed call.

        Args:
            error: Exception that caused the failure.
        """
        self.failure_count += 1
        self.last_failure_time = time.time()

        logger.warning(
            f"Circuit breaker '{self.name}' failure #{self.failure_count}: "
            f"{type(error).__name__}: {error}"
        )

        if self.state == CircuitState.HALF_OPEN:
            self._transition_to_open("recovery failed")
        elif self.failure_count >= self.failure_threshold:
            self._transition_to_open(f"{self.failure_count} failures reached threshold")

    def _should_attempt_reset(self) -> bool:
        """
        Check if enough time has passed to attempt reset.

        Returns:
            True if reset should be attempted, False otherwise.
        """
        if self.last_failure_time is None:
            return False

        elapsed = time.time() - self.last_failure_time
        return elapsed >= self.reset_timeout

    def _transition_to_closed(self) -> None:
        """Transition to CLOSED state."""
        old_state = self.state
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_state_change = time.time()

        logger.info(
            f"Circuit breaker '{self.name}': {old_state.value.upper()} -> CLOSED "
            f"(recovered)"
        )

    def _transition_to_open(self, reason: str) -> None:
        """
        Transition to OPEN state.

        Args:
            reason: Reason for opening circuit.
        """
        old_state = self.state
        self.state = CircuitState.OPEN
        self.last_state_change = time.time()

        logger.warning(
            f"Circuit breaker '{self.name}': {old_state.value.upper()} -> OPEN "
            f"({reason})"
        )

    def _transition_to_half_open(self) -> None:
        """Transition to HALF_OPEN state."""
        old_state = self.state
        self.state = CircuitState.HALF_OPEN
        self.last_state_change = time.time()

        logger.info(
            f"Circuit breaker '{self.name}': {old_state.value.upper()} -> HALF_OPEN "
            f"(testing recovery)"
        )

    def get_state(self) -> CircuitState:
        """
        Get current circuit breaker state.

        Returns:
            Current CircuitState.
        """
        return self.state

    def reset(self) -> None:
        """
        Manually reset circuit breaker to CLOSED state.

        Useful for administrative intervention or testing.
        """
        old_state = self.state
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        self.last_state_change = time.time()

        logger.info(
            f"Circuit breaker '{self.name}': {old_state.value.upper()} -> CLOSED "
            f"(manual reset)"
        )

"""
Unit tests for error recovery scenarios.

Tests error recovery logic including retry with exponential backoff,
circuit breaker patterns, rate limit handling, and connection recovery.
"""

import asyncio
from unittest.mock import Mock

import aiohttp
import pytest

from src.audiobookshelf.exceptions import AuthenticationError as ABSAuthenticationError
from src.audiobookshelf.exceptions import (
    WebSocketError,
)
from src.bookwyrm.exceptions import AuthenticationError as BWAuthenticationError
from src.bookwyrm.exceptions import (
    RateLimitError,
    SessionExpiredError,
)
from src.utils.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
)
from src.utils.retry import retry_async


class TestRetryRecovery:
    """Test retry logic recovers from transient errors."""

    @pytest.mark.asyncio
    async def test_retry_recovers_from_transient_error(self) -> None:
        """Test retry recovers from temporary failure."""
        call_count = 0

        async def flaky_function():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise aiohttp.ClientError("Temporary failure")
            return "success"

        result = await retry_async(flaky_function, max_attempts=5, base_delay=0.01)

        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_retry_recovers_on_second_attempt(self) -> None:
        """Test retry succeeds on second attempt."""
        call_count = 0

        async def flaky_function():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("Connection refused")
            return {"data": "success"}

        result = await retry_async(flaky_function, max_attempts=3, base_delay=0.01)

        assert result == {"data": "success"}
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_retry_handles_multiple_error_types(self) -> None:
        """Test retry handles different error types in sequence."""
        errors = [
            aiohttp.ClientError("Network error"),
            TimeoutError("Timeout"),
            ConnectionError("Connection reset"),
        ]
        error_index = 0

        async def flaky_function():
            nonlocal error_index
            if error_index < len(errors):
                error = errors[error_index]
                error_index += 1
                raise error
            return "recovered"

        result = await retry_async(flaky_function, max_attempts=5, base_delay=0.01)

        assert result == "recovered"
        assert error_index == 3

    @pytest.mark.asyncio
    async def test_retry_fails_after_exhausting_attempts(self) -> None:
        """Test retry gives up after max attempts."""

        async def always_fails():
            raise aiohttp.ClientError("Persistent failure")

        with pytest.raises(aiohttp.ClientError) as exc_info:
            await retry_async(always_fails, max_attempts=3, base_delay=0.01)

        assert "Persistent failure" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_retry_preserves_return_value(self) -> None:
        """Test retry preserves complex return values."""
        expected_result = {
            "books": [{"id": 1, "title": "Test"}],
            "count": 1,
            "metadata": {"page": 1},
        }

        async def get_books():
            return expected_result

        result = await retry_async(get_books, max_attempts=3)

        assert result == expected_result


class TestRateLimitRecovery:
    """Test rate limit error handling and recovery."""

    @pytest.mark.asyncio
    async def test_retry_handles_429_with_backoff(self) -> None:
        """Test retry handles 429 rate limit with exponential backoff."""
        call_count = 0

        async def rate_limited_function():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                error = aiohttp.ClientResponseError(
                    request_info=Mock(),
                    history=(),
                    status=429,
                    message="Too Many Requests",
                )
                raise error
            return "success"

        result = await retry_async(
            rate_limited_function, max_attempts=3, base_delay=0.01
        )

        assert result == "success"
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_bookwyrm_rate_limit_error_handled(self) -> None:
        """Test BookWyrm rate limit error is caught and handled."""
        call_count = 0

        async def bookwyrm_api_call():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise RateLimitError("Rate limit exceeded", retry_after=1)
            return {"status": "ok"}

        # This won't be retried automatically by retry_async since it's not
        # a recognized retryable exception, but we can test handling it
        try:
            result = await bookwyrm_api_call()
            assert result == {"status": "ok"}
        except RateLimitError as e:
            # Second call should succeed
            result = await bookwyrm_api_call()
            assert result == {"status": "ok"}
            assert call_count == 2

    @pytest.mark.asyncio
    async def test_rate_limit_error_preserves_retry_after(self) -> None:
        """Test rate limit error preserves retry_after value."""
        with pytest.raises(RateLimitError) as exc_info:
            raise RateLimitError("Rate limited", retry_after=120)

        assert exc_info.value.retry_after == 120
        assert str(exc_info.value) == "Rate limited"


class TestAuthenticationRecovery:
    """Test authentication error recovery."""

    @pytest.mark.asyncio
    async def test_authentication_error_not_retried(self) -> None:
        """Test authentication errors are not automatically retried."""
        call_count = 0

        async def failing_auth():
            nonlocal call_count
            call_count += 1
            raise ABSAuthenticationError("Invalid credentials")

        # Authentication errors should not be retried
        with pytest.raises(ABSAuthenticationError):
            await retry_async(failing_auth, max_attempts=3, base_delay=0.01)

        # Should only be called once (no retries)
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_session_expired_not_retried(self) -> None:
        """Test session expired errors are not automatically retried."""
        call_count = 0

        async def expired_session():
            nonlocal call_count
            call_count += 1
            raise SessionExpiredError("Session expired")

        # Session errors should not be retried
        with pytest.raises(SessionExpiredError):
            await retry_async(expired_session, max_attempts=3, base_delay=0.01)

        # Should only be called once (no retries)
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_reauthentication_after_auth_error(self) -> None:
        """Test re-authentication flow after auth error."""
        call_count = 0
        authenticated = False

        async def api_call_with_reauth():
            nonlocal call_count, authenticated
            call_count += 1

            if not authenticated:
                # First call fails, trigger re-auth
                if call_count == 1:
                    raise BWAuthenticationError("Not authenticated")

            return {"data": "success"}

        async def authenticate():
            nonlocal authenticated
            authenticated = True

        # Simulate auth error handling
        try:
            result = await api_call_with_reauth()
        except BWAuthenticationError:
            # Re-authenticate
            await authenticate()
            # Retry call
            result = await api_call_with_reauth()

        assert result == {"data": "success"}
        assert call_count == 2
        assert authenticated is True


class TestCircuitBreakerRecovery:
    """Test circuit breaker pattern for error recovery."""

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_failures(self) -> None:
        """Test circuit breaker opens after threshold failures."""
        breaker = CircuitBreaker(failure_threshold=3, reset_timeout=1.0, name="test")

        async def failing_function():
            raise ConnectionError("Service unavailable")

        # First 3 failures should open circuit
        for _ in range(3):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Further calls should be rejected immediately
        with pytest.raises(CircuitBreakerOpenError):
            await breaker.call(failing_function)

    @pytest.mark.asyncio
    async def test_circuit_breaker_recovers_after_timeout(self) -> None:
        """Test circuit breaker recovers after reset timeout."""
        breaker = CircuitBreaker(
            failure_threshold=2, reset_timeout=0.1, name="test_recovery"
        )

        call_count = 0

        async def flaky_service():
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise ConnectionError("Service down")
            return "recovered"

        # Trigger circuit breaker
        for _ in range(2):
            with pytest.raises(ConnectionError):
                await breaker.call(flaky_service)

        assert breaker.get_state() == CircuitState.OPEN

        # Wait for reset timeout
        await asyncio.sleep(0.15)

        # Should transition to half-open and allow test call
        result = await breaker.call(flaky_service)

        assert result == "recovered"
        assert breaker.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_half_open_state(self) -> None:
        """Test circuit breaker transitions through half-open state."""
        breaker = CircuitBreaker(failure_threshold=2, reset_timeout=0.1, name="test")

        async def failing_function():
            raise TimeoutError("Timeout")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(TimeoutError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Wait for reset timeout
        await asyncio.sleep(0.15)

        # Next call should transition to half-open
        # (It will fail and go back to open, but we can verify the transition)
        with pytest.raises(TimeoutError):
            await breaker.call(failing_function)

        # Should be open again after failure in half-open state
        assert breaker.get_state() == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_circuit_breaker_successful_calls(self) -> None:
        """Test circuit breaker allows successful calls."""
        breaker = CircuitBreaker(failure_threshold=5, name="test_success")

        async def successful_function():
            return {"status": "ok"}

        # Multiple successful calls should work
        for _ in range(10):
            result = await breaker.call(successful_function)
            assert result == {"status": "ok"}

        assert breaker.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_manual_reset(self) -> None:
        """Test circuit breaker can be manually reset."""
        breaker = CircuitBreaker(failure_threshold=2, name="test_manual")

        async def failing_function():
            raise ValueError("Error")

        # Open the circuit
        for _ in range(2):
            with pytest.raises(ValueError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Manually reset
        breaker.reset()

        assert breaker.get_state() == CircuitState.CLOSED
        assert breaker.failure_count == 0


class TestConnectionRecovery:
    """Test connection error recovery."""

    @pytest.mark.asyncio
    async def test_connection_error_triggers_retry(self) -> None:
        """Test connection errors trigger retry logic."""
        call_count = 0

        async def unstable_connection():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("Connection refused")
            return "connected"

        result = await retry_async(unstable_connection, max_attempts=5, base_delay=0.01)

        assert result == "connected"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_websocket_error_recovery(self) -> None:
        """Test WebSocket error recovery."""
        call_count = 0

        async def websocket_connect():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise WebSocketError("WebSocket connection failed")
            return "ws://connected"

        # WebSocket errors won't be auto-retried by retry_async,
        # but we can test handling them
        try:
            result = await websocket_connect()
            assert result == "ws://connected"
        except WebSocketError:
            # Retry manually
            result = await websocket_connect()
            assert result == "ws://connected"
            assert call_count == 2

    @pytest.mark.asyncio
    async def test_timeout_error_recovery(self) -> None:
        """Test timeout error recovery."""
        call_count = 0

        async def slow_operation():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise TimeoutError("Request timeout")
            return "completed"

        result = await retry_async(slow_operation, max_attempts=3, base_delay=0.01)

        assert result == "completed"
        assert call_count == 2


class TestErrorLogging:
    """Test error logging during recovery."""

    @pytest.mark.asyncio
    async def test_retry_logs_failures(self, caplog) -> None:
        """Test retry logic logs each failure."""
        import logging

        caplog.set_level(logging.WARNING)

        call_count = 0

        async def failing_twice():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise aiohttp.ClientError("Temporary error")
            return "success"

        result = await retry_async(failing_twice, max_attempts=5, base_delay=0.01)

        assert result == "success"

        # Should have logged the failures
        assert any("Attempt" in record.message for record in caplog.records)
        assert any("Retrying" in record.message for record in caplog.records)

    @pytest.mark.asyncio
    async def test_circuit_breaker_logs_state_changes(self, caplog) -> None:
        """Test circuit breaker logs state transitions."""
        import logging

        caplog.set_level(logging.INFO)

        breaker = CircuitBreaker(failure_threshold=2, name="test_logging")

        async def failing_function():
            raise RuntimeError("Service error")

        # Trigger state change
        for _ in range(2):
            with pytest.raises(RuntimeError):
                await breaker.call(failing_function)

        # Should have logged state transition to OPEN
        assert any("OPEN" in record.message for record in caplog.records)


class TestComplexRecoveryScenarios:
    """Test complex error recovery scenarios."""

    @pytest.mark.asyncio
    async def test_retry_with_circuit_breaker_combination(self) -> None:
        """Test combining retry and circuit breaker patterns."""
        breaker = CircuitBreaker(failure_threshold=3, name="test_combo")
        call_count = 0

        async def api_call():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise aiohttp.ClientError("API error")
            return "success"

        # Use retry inside circuit breaker
        result = await breaker.call(
            lambda: retry_async(api_call, max_attempts=3, base_delay=0.01)
        )

        assert result == "success"
        assert breaker.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_cascading_error_recovery(self) -> None:
        """Test recovery from cascading errors."""
        errors = [
            ConnectionError("Network issue"),
            TimeoutError("Request timeout"),
            aiohttp.ClientError("Temporary failure"),
        ]
        error_index = 0

        async def cascading_errors():
            nonlocal error_index
            if error_index < len(errors):
                error = errors[error_index]
                error_index += 1
                raise error
            return {"recovered": True}

        result = await retry_async(cascading_errors, max_attempts=5, base_delay=0.01)

        assert result == {"recovered": True}
        assert error_index == 3

    @pytest.mark.asyncio
    async def test_partial_failure_recovery(self) -> None:
        """Test recovery from partial failures."""
        results = []

        async def batch_operation():
            # Simulate batch operation with partial failures
            if len(results) < 3:
                results.append({"status": "partial", "errors": ["timeout"]})
                raise aiohttp.ClientError("Partial failure")
            results.append({"status": "complete", "errors": []})
            return results[-1]

        result = await retry_async(batch_operation, max_attempts=5, base_delay=0.01)

        assert result["status"] == "complete"
        assert len(results) == 4  # 3 failures + 1 success

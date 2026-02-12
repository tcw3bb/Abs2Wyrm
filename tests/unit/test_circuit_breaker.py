"""
Unit tests for circuit breaker implementation.

Tests circuit breaker states, transitions, and behavior under various
failure scenarios.
"""

import asyncio
import time

import pytest

from src.utils.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    CircuitState,
)


class TestCircuitBreaker:
    """Test suite for CircuitBreaker class."""

    @pytest.fixture
    def breaker(self):
        """Create circuit breaker with test configuration."""
        return CircuitBreaker(
            failure_threshold=3,
            reset_timeout=0.5,
            name="test_breaker",
        )

    @pytest.mark.asyncio
    async def test_circuit_breaker_closed_allows_calls(self, breaker):
        """Test that CLOSED circuit allows calls to pass through."""

        async def successful_function():
            return "success"

        result = await breaker.call(successful_function)

        assert result == "success"
        assert breaker.get_state() == CircuitState.CLOSED
        assert breaker.failure_count == 0
        assert breaker.success_count == 1

    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_threshold(self, breaker):
        """Test that circuit opens after failure threshold is reached."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Execute failures up to threshold
        for i in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

            # Should be CLOSED until threshold reached
            if i < breaker.failure_threshold - 1:
                assert breaker.get_state() == CircuitState.CLOSED
            else:
                assert breaker.get_state() == CircuitState.OPEN

        # Verify circuit is OPEN
        assert breaker.get_state() == CircuitState.OPEN
        assert breaker.failure_count == breaker.failure_threshold

    @pytest.mark.asyncio
    async def test_circuit_breaker_open_fast_fails(self, breaker):
        """Test that OPEN circuit fast-fails without calling function."""

        call_count = 0

        async def failing_function():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("Network error")

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN
        initial_call_count = call_count

        # Try to call while circuit is OPEN
        with pytest.raises(CircuitBreakerOpenError):
            await breaker.call(failing_function)

        # Function should not have been called
        assert call_count == initial_call_count

    @pytest.mark.asyncio
    async def test_circuit_breaker_resets_after_timeout(self, breaker):
        """Test that circuit transitions to HALF_OPEN after timeout."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Wait for reset timeout
        await asyncio.sleep(breaker.reset_timeout + 0.1)

        # Next call should transition to HALF_OPEN (and fail)
        with pytest.raises(ConnectionError):
            await breaker.call(failing_function)

        # Circuit should be OPEN again (failure in HALF_OPEN)
        assert breaker.get_state() == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_half_open_state_recovery(self, breaker):
        """Test successful recovery from HALF_OPEN to CLOSED."""

        call_count = 0

        async def conditional_function():
            nonlocal call_count
            call_count += 1
            if call_count <= breaker.failure_threshold:
                raise ConnectionError("Network error")
            return "recovered"

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(conditional_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Wait for reset timeout
        await asyncio.sleep(breaker.reset_timeout + 0.1)

        # Successful call should close the circuit
        result = await breaker.call(conditional_function)

        assert result == "recovered"
        assert breaker.get_state() == CircuitState.CLOSED
        assert breaker.failure_count == 0

    @pytest.mark.asyncio
    async def test_half_open_state_failure(self, breaker):
        """Test that failure in HALF_OPEN reopens circuit."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN
        failure_time = breaker.last_failure_time

        # Wait for reset timeout
        await asyncio.sleep(breaker.reset_timeout + 0.1)

        # Fail in HALF_OPEN state
        with pytest.raises(ConnectionError):
            await breaker.call(failing_function)

        # Should be OPEN again
        assert breaker.get_state() == CircuitState.OPEN
        assert breaker.last_failure_time > failure_time

    @pytest.mark.asyncio
    async def test_reset_clears_state(self, breaker):
        """Test that manual reset clears circuit breaker state."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN
        assert breaker.failure_count > 0

        # Manual reset
        breaker.reset()

        assert breaker.get_state() == CircuitState.CLOSED
        assert breaker.failure_count == 0
        assert breaker.success_count == 0
        assert breaker.last_failure_time is None

    @pytest.mark.asyncio
    async def test_success_resets_failure_count(self, breaker):
        """Test that successful calls reset failure count in CLOSED state."""

        call_count = 0

        async def conditional_function():
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("Transient error")
            return "success"

        # First call fails
        with pytest.raises(ConnectionError):
            await breaker.call(conditional_function)

        assert breaker.failure_count == 1
        assert breaker.get_state() == CircuitState.CLOSED

        # Second call succeeds
        result = await breaker.call(conditional_function)

        assert result == "success"
        assert breaker.failure_count == 0
        assert breaker.success_count == 1
        assert breaker.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_with_args_and_kwargs(self, breaker):
        """Test that circuit breaker passes args and kwargs correctly."""

        async def function_with_params(a, b, c=None):
            return f"a={a}, b={b}, c={c}"

        result = await breaker.call(function_with_params, 1, 2, c=3)

        assert result == "a=1, b=2, c=3"
        assert breaker.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_multiple_circuit_breakers_independent(self):
        """Test that multiple circuit breakers operate independently."""
        breaker1 = CircuitBreaker(failure_threshold=2, name="breaker1")
        breaker2 = CircuitBreaker(failure_threshold=2, name="breaker2")

        async def failing_function():
            raise ConnectionError("Network error")

        async def successful_function():
            return "success"

        # Open breaker1
        for _ in range(breaker1.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker1.call(failing_function)

        assert breaker1.get_state() == CircuitState.OPEN
        assert breaker2.get_state() == CircuitState.CLOSED

        # breaker2 should still work
        result = await breaker2.call(successful_function)
        assert result == "success"
        assert breaker2.get_state() == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_circuit_breaker_doesnt_open_before_threshold(self, breaker):
        """Test that circuit doesn't open before threshold is reached."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Execute failures just below threshold
        for i in range(breaker.failure_threshold - 1):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

            assert breaker.get_state() == CircuitState.CLOSED
            assert breaker.failure_count == i + 1

    @pytest.mark.asyncio
    async def test_timeout_not_reached_stays_open(self, breaker):
        """Test that circuit stays OPEN if timeout not reached."""

        async def failing_function():
            raise ConnectionError("Network error")

        # Open the circuit
        for _ in range(breaker.failure_threshold):
            with pytest.raises(ConnectionError):
                await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

        # Wait less than reset timeout
        await asyncio.sleep(breaker.reset_timeout / 2)

        # Should still be OPEN and fast-fail
        with pytest.raises(CircuitBreakerOpenError):
            await breaker.call(failing_function)

        assert breaker.get_state() == CircuitState.OPEN

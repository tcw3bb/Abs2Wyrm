"""
Unit tests for retry utilities.

Tests exponential backoff, Retry-After header handling,
and retry logic for transient errors.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from src.utils.retry import retry_async, _calculate_delay, _get_retry_after


class TestRetryAsync:
    """Tests for retry_async function."""

    @pytest.mark.asyncio
    async def test_should_succeed_on_first_attempt(self) -> None:
        """Test that successful function returns immediately."""
        # Arrange
        mock_func = AsyncMock(return_value="success")

        # Act
        result = await retry_async(mock_func, max_attempts=3)

        # Assert
        assert result == "success"
        assert mock_func.call_count == 1

    @pytest.mark.asyncio
    async def test_should_retry_on_network_error(self) -> None:
        """Test retry on network errors."""
        # Arrange
        mock_func = AsyncMock(
            side_effect=[
                aiohttp.ClientError("Network error"),
                aiohttp.ClientError("Network error"),
                "success",
            ]
        )

        # Act
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.01,  # Fast for testing
        )

        # Assert
        assert result == "success"
        assert mock_func.call_count == 3

    @pytest.mark.asyncio
    async def test_should_retry_on_timeout_error(self) -> None:
        """Test retry on timeout errors."""
        # Arrange
        mock_func = AsyncMock(
            side_effect=[
                asyncio.TimeoutError("Timeout"),
                "success",
            ]
        )

        # Act
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.01,
        )

        # Assert
        assert result == "success"
        assert mock_func.call_count == 2

    @pytest.mark.asyncio
    async def test_should_retry_on_connection_error(self) -> None:
        """Test retry on connection errors."""
        # Arrange
        mock_func = AsyncMock(
            side_effect=[
                ConnectionError("Connection failed"),
                "success",
            ]
        )

        # Act
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.01,
        )

        # Assert
        assert result == "success"
        assert mock_func.call_count == 2

    @pytest.mark.asyncio
    async def test_should_not_retry_on_client_errors(self) -> None:
        """Test that 4xx errors (except 429) are not retried."""
        # Arrange
        error = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=400,
            message="Bad Request",
        )
        mock_func = AsyncMock(side_effect=error)

        # Act & Assert
        with pytest.raises(aiohttp.ClientResponseError):
            await retry_async(mock_func, max_attempts=3)

        # Should not retry
        assert mock_func.call_count == 1

    @pytest.mark.asyncio
    async def test_should_retry_on_429_rate_limit(self) -> None:
        """Test that 429 errors are retried."""
        # Arrange
        error_429 = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=429,
            message="Too Many Requests",
        )
        mock_func = AsyncMock(
            side_effect=[
                error_429,
                "success",
            ]
        )

        # Act
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.01,
        )

        # Assert
        assert result == "success"
        assert mock_func.call_count == 2

    @pytest.mark.asyncio
    async def test_should_retry_on_server_errors(self) -> None:
        """Test that 5xx errors are retried."""
        # Arrange
        error_500 = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=500,
            message="Internal Server Error",
        )
        mock_func = AsyncMock(
            side_effect=[
                error_500,
                error_500,
                "success",
            ]
        )

        # Act
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.01,
        )

        # Assert
        assert result == "success"
        assert mock_func.call_count == 3

    @pytest.mark.asyncio
    async def test_should_raise_after_max_retries_exhausted(self) -> None:
        """Test that error is raised after max retries."""
        # Arrange
        mock_func = AsyncMock(
            side_effect=aiohttp.ClientError("Persistent error")
        )

        # Act & Assert
        with pytest.raises(aiohttp.ClientError):
            await retry_async(mock_func, max_attempts=3, base_delay=0.01)

        # Should try 3 times
        assert mock_func.call_count == 3

    @pytest.mark.asyncio
    async def test_should_not_retry_unexpected_errors(self) -> None:
        """Test that unexpected errors are not retried."""
        # Arrange
        mock_func = AsyncMock(side_effect=ValueError("Unexpected error"))

        # Act & Assert
        with pytest.raises(ValueError):
            await retry_async(mock_func, max_attempts=3)

        # Should not retry
        assert mock_func.call_count == 1

    @pytest.mark.asyncio
    async def test_should_use_exponential_backoff(self) -> None:
        """Test exponential backoff timing."""
        # Arrange
        mock_func = AsyncMock(
            side_effect=[
                aiohttp.ClientError("Error 1"),
                aiohttp.ClientError("Error 2"),
                "success",
            ]
        )

        # Act
        start_time = asyncio.get_event_loop().time()
        result = await retry_async(
            mock_func,
            max_attempts=3,
            base_delay=0.1,
            backoff_exponent=2.0,
        )
        end_time = asyncio.get_event_loop().time()

        # Assert
        assert result == "success"
        # First retry: 0.1s, Second retry: 0.2s = total ~0.3s
        elapsed = end_time - start_time
        assert 0.25 < elapsed < 0.4  # Allow some margin


class TestCalculateDelay:
    """Tests for _calculate_delay helper function."""

    def test_should_calculate_exponential_backoff(self) -> None:
        """Test exponential backoff calculation."""
        # Base delay 1.0, exponent 2.0
        assert _calculate_delay(0, 1.0, 2.0) == 1.0  # 1 * 2^0
        assert _calculate_delay(1, 1.0, 2.0) == 2.0  # 1 * 2^1
        assert _calculate_delay(2, 1.0, 2.0) == 4.0  # 1 * 2^2
        assert _calculate_delay(3, 1.0, 2.0) == 8.0  # 1 * 2^3

    def test_should_handle_different_base_delays(self) -> None:
        """Test different base delays."""
        assert _calculate_delay(0, 2.0, 2.0) == 2.0
        assert _calculate_delay(1, 2.0, 2.0) == 4.0
        assert _calculate_delay(2, 0.5, 2.0) == 2.0

    def test_should_handle_different_exponents(self) -> None:
        """Test different backoff exponents."""
        assert _calculate_delay(1, 1.0, 3.0) == 3.0  # 1 * 3^1
        assert _calculate_delay(2, 1.0, 3.0) == 9.0  # 1 * 3^2


class TestGetRetryAfter:
    """Tests for _get_retry_after helper function."""

    @pytest.mark.asyncio
    async def test_should_extract_numeric_retry_after(self) -> None:
        """Test extraction of numeric Retry-After header."""
        # Arrange
        error = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=429,
            message="Rate limited",
        )
        error.headers = {"Retry-After": "60"}

        # Act
        retry_after = await _get_retry_after(error)

        # Assert
        assert retry_after == 60.0

    @pytest.mark.asyncio
    async def test_should_return_none_if_header_missing(self) -> None:
        """Test that None is returned if header is missing."""
        # Arrange
        error = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=429,
            message="Rate limited",
        )
        error.headers = {}

        # Act
        retry_after = await _get_retry_after(error)

        # Assert
        assert retry_after is None

    @pytest.mark.asyncio
    async def test_should_return_none_if_header_not_numeric(self) -> None:
        """Test that None is returned for non-numeric header."""
        # Arrange
        error = aiohttp.ClientResponseError(
            request_info=MagicMock(),
            history=(),
            status=429,
            message="Rate limited",
        )
        error.headers = {"Retry-After": "Mon, 01 Jan 2024 00:00:00 GMT"}

        # Act
        retry_after = await _get_retry_after(error)

        # Assert
        assert retry_after is None

"""
Retry utilities with exponential backoff.

Provides async retry logic for handling transient errors in API calls,
with support for exponential backoff and Retry-After headers.
"""

import asyncio
import logging
from typing import Any, Callable, Optional, TypeVar

import aiohttp

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def retry_async(
    func: Callable[..., Any],
    max_attempts: int = 3,
    base_delay: float = 1.0,
    backoff_exponent: float = 2.0,
) -> Any:
    """
    Retry async function with exponential backoff.

    Handles transient errors (network, timeout) and respects Retry-After
    header if present in HTTP responses.

    Args:
        func: Async callable to retry.
        max_attempts: Maximum number of attempts (default 3).
        base_delay: Initial delay in seconds (default 1.0).
        backoff_exponent: Backoff multiplier (default 2.0).

    Returns:
        Result from successful function call.

    Raises:
        Exception: Last exception if all retries fail.

    Example:
        result = await retry_async(
            lambda: client.get_book(123),
            max_attempts=5,
            base_delay=2.0
        )
    """
    last_exception: Optional[Exception] = None

    for attempt in range(max_attempts):
        try:
            logger.debug(f"Attempt {attempt + 1}/{max_attempts} for {func.__name__}")
            result = await func()

            if attempt > 0:
                logger.info(
                    f"Retry succeeded on attempt {attempt + 1}/{max_attempts} "
                    f"for {func.__name__}"
                )

            return result

        except aiohttp.ClientResponseError as e:
            last_exception = e

            # Don't retry client errors (4xx except 429)
            if 400 <= e.status < 500 and e.status != 429:
                logger.error(
                    f"Client error {e.status} for {func.__name__}, "
                    f"not retrying: {e}"
                )
                raise

            # Handle 429 with Retry-After header
            retry_after = await _get_retry_after(e)

            if attempt < max_attempts - 1:
                delay = (
                    retry_after
                    if retry_after
                    else _calculate_delay(attempt, base_delay, backoff_exponent)
                )

                logger.warning(
                    f"Attempt {attempt + 1}/{max_attempts} failed for "
                    f"{func.__name__}: {e.status} {e.message}. "
                    f"Retrying in {delay:.1f}s..."
                )

                await asyncio.sleep(delay)
            else:
                logger.error(
                    f"All {max_attempts} attempts failed for {func.__name__}: "
                    f"{e.status} {e.message}"
                )

        except (
            aiohttp.ClientError,
            asyncio.TimeoutError,
            ConnectionError,
        ) as e:
            last_exception = e

            if attempt < max_attempts - 1:
                delay = _calculate_delay(attempt, base_delay, backoff_exponent)

                logger.warning(
                    f"Attempt {attempt + 1}/{max_attempts} failed for "
                    f"{func.__name__}: {type(e).__name__}: {e}. "
                    f"Retrying in {delay:.1f}s..."
                )

                await asyncio.sleep(delay)
            else:
                logger.error(
                    f"All {max_attempts} attempts failed for {func.__name__}: "
                    f"{type(e).__name__}: {e}"
                )

        except Exception as e:
            # Don't retry unexpected errors
            logger.error(
                f"Unexpected error in {func.__name__}, not retrying: "
                f"{type(e).__name__}: {e}"
            )
            raise

    # All retries exhausted
    if last_exception:
        raise last_exception

    # Should never reach here
    raise RuntimeError(f"Retry logic failed for {func.__name__}")


def _calculate_delay(
    attempt: int,
    base_delay: float,
    backoff_exponent: float,
) -> float:
    """
    Calculate exponential backoff delay.

    Args:
        attempt: Current attempt number (0-indexed).
        base_delay: Base delay in seconds.
        backoff_exponent: Exponential backoff multiplier.

    Returns:
        Delay in seconds.
    """
    return base_delay * (backoff_exponent**attempt)


async def _get_retry_after(
    error: aiohttp.ClientResponseError,
) -> Optional[float]:
    """
    Extract Retry-After header from HTTP error response.

    Args:
        error: HTTP response error.

    Returns:
        Retry-after delay in seconds, or None if not present.
    """
    try:
        # Check if headers are available
        if not hasattr(error, "headers") or not error.headers:
            return None

        retry_after = error.headers.get("Retry-After")
        if not retry_after:
            return None

        # Try to parse as integer (seconds)
        try:
            return float(retry_after)
        except ValueError:
            # Could be HTTP date format, ignore for now
            logger.debug(f"Retry-After header present but not numeric: {retry_after}")
            return None

    except Exception as e:
        logger.debug(f"Failed to extract Retry-After header: {e}")
        return None

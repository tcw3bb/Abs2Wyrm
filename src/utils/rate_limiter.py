"""
Token bucket rate limiter for API request throttling.
"""

import asyncio
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Token bucket rate limiter.

    Implements token bucket algorithm to limit request rate.
    Tokens are refilled continuously based on refill rate.

    Args:
        capacity: Maximum number of tokens (burst size).
        refill_rate: Tokens refilled per second.
        name: Optional name for logging purposes.
    """

    def __init__(self, capacity: int, refill_rate: float, name: Optional[str] = None):
        """
        Initialize rate limiter.

        Args:
            capacity: Maximum number of tokens (burst capacity).
            refill_rate: Tokens refilled per second.
            name: Optional name for logging (default: "RateLimiter").
        """
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.name = name or "RateLimiter"
        self.tokens = float(capacity)
        self.last_refill = time.time()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: int = 1) -> None:
        """
        Acquire tokens, waiting if necessary.

        Refills tokens based on elapsed time and waits if insufficient
        tokens are available.

        Args:
            tokens: Number of tokens to acquire (default 1).
        """
        async with self._lock:
            now = time.time()
            elapsed = now - self.last_refill

            # Refill tokens based on elapsed time
            self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
            self.last_refill = now

            # Wait if insufficient tokens available
            if self.tokens < tokens:
                wait_time = (tokens - self.tokens) / self.refill_rate
                logger.debug(
                    f"{self.name}: Rate limit reached, waiting {wait_time:.2f}s "
                    f"(tokens: {self.tokens:.2f}/{self.capacity})"
                )
                await asyncio.sleep(wait_time)
                self.tokens = 0
                self.last_refill = time.time()
            else:
                self.tokens -= tokens
                logger.debug(
                    f"{self.name}: Token acquired "
                    f"(remaining: {self.tokens:.2f}/{self.capacity})"
                )

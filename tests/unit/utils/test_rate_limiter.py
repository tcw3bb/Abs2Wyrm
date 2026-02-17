"""
Unit tests for RateLimiter utility.
"""

import asyncio
import time

import pytest

from src.utils.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_rate_limiter_basic():
    """Test basic token acquisition"""
    limiter = RateLimiter(capacity=10, refill_rate=10.0, name="test")

    # Should acquire immediately
    start = time.time()
    await limiter.acquire(5)
    elapsed = time.time() - start

    assert elapsed < 0.1  # Should be nearly instant


@pytest.mark.asyncio
async def test_rate_limiter_waiting():
    """Test that rate limiter waits when tokens exhausted"""
    limiter = RateLimiter(capacity=2, refill_rate=10.0, name="test")

    # Exhaust tokens
    await limiter.acquire(2)

    # This should wait ~0.1s for 1 token to refill
    start = time.time()
    await limiter.acquire(1)
    elapsed = time.time() - start

    assert elapsed >= 0.05  # Should have waited


@pytest.mark.asyncio
async def test_rate_limiter_concurrent():
    """Test concurrent acquisition"""
    limiter = RateLimiter(capacity=5, refill_rate=10.0, name="test")

    async def acquire_one():
        await limiter.acquire(1)

    # Fire 5 concurrent requests
    await asyncio.gather(*[acquire_one() for _ in range(5)])

    # All should complete without error


@pytest.mark.asyncio
async def test_rate_limiter_refill():
    """Test token refill over time"""
    limiter = RateLimiter(capacity=10, refill_rate=10.0, name="test")

    # Exhaust tokens
    await limiter.acquire(10)

    # Wait for refill (1 second = 10 tokens)
    await asyncio.sleep(0.5)

    # Should have ~5 tokens available now
    start = time.time()
    await limiter.acquire(5)
    elapsed = time.time() - start

    assert elapsed < 0.1  # Should be nearly instant


@pytest.mark.asyncio
async def test_rate_limiter_burst():
    """Test burst capacity"""
    limiter = RateLimiter(capacity=10, refill_rate=1.0, name="test")

    # Should handle burst up to capacity
    start = time.time()
    await limiter.acquire(10)
    elapsed = time.time() - start

    assert elapsed < 0.1  # Should be nearly instant

    # Next request should wait
    start = time.time()
    await limiter.acquire(1)
    elapsed = time.time() - start

    assert elapsed >= 0.5  # Should wait for at least 1 token to refill


@pytest.mark.asyncio
async def test_rate_limiter_default_name():
    """Test that default name is set when not provided"""
    limiter = RateLimiter(capacity=10, refill_rate=10.0)

    assert limiter.name == "RateLimiter"


@pytest.mark.asyncio
async def test_rate_limiter_custom_name():
    """Test that custom name is used"""
    limiter = RateLimiter(capacity=10, refill_rate=10.0, name="CustomLimiter")

    assert limiter.name == "CustomLimiter"


@pytest.mark.asyncio
async def test_rate_limiter_single_token_default():
    """Test that acquire() defaults to 1 token"""
    limiter = RateLimiter(capacity=10, refill_rate=10.0, name="test")

    # Acquire without specifying tokens
    await limiter.acquire()

    # Should have 9 tokens remaining
    assert limiter.tokens == 9.0

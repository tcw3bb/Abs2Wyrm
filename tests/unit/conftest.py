"""Unit-test specific pytest fixtures."""

from collections.abc import Generator

import pytest

from src.middleware.rate_limit import limiter


@pytest.fixture(autouse=True)
def disable_rate_limiter_for_unit_tests() -> Generator[None, None, None]:
    """Disable SlowAPI limiter during unit tests to avoid cross-test state leaks."""
    previous_enabled = limiter.enabled
    limiter.enabled = False
    try:
        yield
    finally:
        limiter.enabled = previous_enabled

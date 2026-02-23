"""
Conftest for debug tests - skips tests unless --manual flag is passed.

Debug tests require live external services (BookWyrm, Audiobookshelf) to be running.
"""

import pytest


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip debug tests unless --manual flag is passed."""
    if config.getoption("--manual", default=False):
        return

    skip_manual = pytest.mark.skip(reason="Debug test requires --manual flag")
    for item in items:
        # Skip all tests in the debug folder unless --manual is passed
        if "tests/debug" in str(item.fspath):
            item.add_marker(skip_manual)

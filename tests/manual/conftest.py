"""
Configuration for manual/debug tests.

These tests are skipped by default and require external services.
Run with: pytest tests/manual -v --manual
"""

import pytest


def pytest_collection_modifyitems(config, items):
    """Skip manual tests unless --manual flag is passed."""
    if not config.getoption("--manual", default=False):
        skip_manual = pytest.mark.skip(reason="Manual tests require --manual flag")
        for item in items:
            if "manual" in str(item.fspath):
                item.add_marker(skip_manual)

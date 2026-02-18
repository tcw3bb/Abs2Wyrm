"""Pytest configuration and fixtures for integration tests."""

import os
from collections.abc import Generator

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.encryption import encrypt_password
from src.database.models import User

TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def setup_test_env() -> Generator[None, None, None]:
    """Set up test environment variables for each test."""
    old_env = {
        "ENCRYPTION_KEY": os.environ.get("ENCRYPTION_KEY"),
        "ABS_URL": os.environ.get("ABS_URL"),
        "BOOKWYRM_DOMAIN": os.environ.get("BOOKWYRM_DOMAIN"),
        "DATABASE_URL": os.environ.get("DATABASE_URL"),
    }

    os.environ["ENCRYPTION_KEY"] = TEST_ENCRYPTION_KEY
    os.environ["ABS_URL"] = "http://localhost:8080"
    os.environ["BOOKWYRM_DOMAIN"] = "bookwyrm.example.com"
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./data/test_integration.db"

    from src.database.encryption import _get_encryption_key

    _get_encryption_key.cache_clear()

    yield

    for key, value in old_env.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    _get_encryption_key.cache_clear()


@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user in the database."""
    user = User(
        username="test_user",
        abs_password=encrypt_password("TestPass123!"),
        bookwyrm_username="test_bw_user",
        bookwyrm_password=encrypt_password("BwPass123!"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    yield user

    await db_session.delete(user)
    await db_session.commit()

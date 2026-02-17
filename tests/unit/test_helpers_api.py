"""
Unit tests for API helper functions and decorators.

Tests the error handling decorator to ensure consistent error responses
across API endpoints.
"""

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from src.api.helpers import handle_db_errors


@pytest.mark.asyncio
async def test_handle_db_errors_sqlalchemy():
    """Test that SQLAlchemyError is converted to 500 HTTPException."""

    @handle_db_errors
    async def failing_func():
        raise SQLAlchemyError("Database connection failed")

    with pytest.raises(HTTPException) as exc_info:
        await failing_func()

    assert exc_info.value.status_code == 500
    assert "Database error" in exc_info.value.detail


@pytest.mark.asyncio
async def test_handle_db_errors_value_error():
    """Test that ValueError is converted to 400 HTTPException."""

    @handle_db_errors
    async def failing_func():
        raise ValueError("Invalid input: username required")

    with pytest.raises(HTTPException) as exc_info:
        await failing_func()

    assert exc_info.value.status_code == 400
    assert "Invalid input: username required" in exc_info.value.detail


@pytest.mark.asyncio
async def test_handle_db_errors_generic_exception():
    """Test that generic Exception is converted to 500 HTTPException."""

    @handle_db_errors
    async def failing_func():
        raise RuntimeError("Unexpected error occurred")

    with pytest.raises(HTTPException) as exc_info:
        await failing_func()

    assert exc_info.value.status_code == 500
    assert "Internal server error" in exc_info.value.detail


@pytest.mark.asyncio
async def test_handle_db_errors_http_exception_passthrough():
    """Test that HTTPException is re-raised without modification."""

    @handle_db_errors
    async def failing_func():
        raise HTTPException(status_code=404, detail="User not found")

    with pytest.raises(HTTPException) as exc_info:
        await failing_func()

    # Should preserve original status code and detail
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "User not found"


@pytest.mark.asyncio
async def test_handle_db_errors_success():
    """Test that successful function calls pass through unchanged."""

    @handle_db_errors
    async def successful_func(x: int, y: int) -> int:
        return x + y

    result = await successful_func(5, 3)
    assert result == 8


@pytest.mark.asyncio
async def test_handle_db_errors_preserves_function_metadata():
    """Test that @wraps preserves function name and docstring."""

    @handle_db_errors
    async def example_function():
        """Example function docstring."""
        return "result"

    assert example_function.__name__ == "example_function"
    assert "Example function docstring" in example_function.__doc__


@pytest.mark.asyncio
async def test_handle_db_errors_with_args_and_kwargs():
    """Test that decorator works with functions using args and kwargs."""

    @handle_db_errors
    async def func_with_params(a: int, b: int, c: int = 10) -> int:
        return a + b + c

    result = await func_with_params(1, 2, c=3)
    assert result == 6

    result = await func_with_params(1, 2)
    assert result == 13

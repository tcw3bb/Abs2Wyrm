"""
Unit tests for health check logic.

Tests health checker functionality including database checks,
external service checks, and WebSocket connection checks.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.monitoring.health import HealthChecker, HealthStatus


@pytest.fixture
def mock_db_session_factory():
    """Mock database session factory."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def factory():
        session = AsyncMock(spec=AsyncSession)

        # Mock execute to return a result with scalar_one
        mock_result = MagicMock()
        mock_result.scalar_one = MagicMock(return_value=1)
        session.execute = AsyncMock(return_value=mock_result)

        yield session

    return factory


@pytest.fixture
def health_checker(mock_db_session_factory):
    """Create health checker instance."""
    return HealthChecker(mock_db_session_factory, timeout=5.0)


@pytest.mark.asyncio
async def test_database_check_healthy(health_checker):
    """Test database health check when database is healthy."""
    result = await health_checker.check_database()

    assert result["status"] == HealthStatus.HEALTHY
    assert result["message"] == "Database connected"


@pytest.mark.asyncio
async def test_database_check_timeout():
    """Test database health check when database times out."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def slow_factory():
        session = AsyncMock(spec=AsyncSession)

        # Simulate slow query
        async def slow_execute(*args, **kwargs):
            await asyncio.sleep(10)
            return MagicMock()

        session.execute = slow_execute
        yield session

    checker = HealthChecker(slow_factory, timeout=0.1)
    result = await checker.check_database()

    assert result["status"] == HealthStatus.UNHEALTHY
    assert "timeout" in result["message"].lower()


@pytest.mark.asyncio
async def test_database_check_error():
    """Test database health check when database has an error."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def error_factory():
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock(side_effect=Exception("Connection failed"))
        yield session

    checker = HealthChecker(error_factory, timeout=5.0)
    result = await checker.check_database()

    assert result["status"] == HealthStatus.UNHEALTHY
    assert "error" in result["message"].lower()


@pytest.mark.asyncio
async def test_external_service_check_healthy(health_checker):
    """Test external service check when service is reachable."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def mock_head(*args, **kwargs):
        response = AsyncMock()
        response.status = 200
        yield response

    mock_session = MagicMock()
    mock_session.head = mock_head
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "src.monitoring.health.aiohttp.ClientSession", return_value=mock_session
    ):
        result = await health_checker.check_external_service(
            "https://example.com", "TestService"
        )

    assert result["status"] == HealthStatus.HEALTHY
    assert "reachable" in result["message"].lower()


@pytest.mark.asyncio
async def test_external_service_check_server_error(health_checker):
    """Test external service check when service returns 500 error."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def mock_head(*args, **kwargs):
        response = AsyncMock()
        response.status = 500
        yield response

    mock_session = MagicMock()
    mock_session.head = mock_head
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "src.monitoring.health.aiohttp.ClientSession", return_value=mock_session
    ):
        result = await health_checker.check_external_service(
            "https://example.com", "TestService"
        )

    assert result["status"] == HealthStatus.DEGRADED
    assert "500" in result["message"]


@pytest.mark.asyncio
async def test_external_service_check_timeout():
    """Test external service check when service times out."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def slow_head(*args, **kwargs):
        await asyncio.sleep(10)
        response = AsyncMock()
        yield response

    @asynccontextmanager
    async def mock_factory():
        session = AsyncMock(spec=AsyncSession)
        yield session

    mock_session = MagicMock()
    mock_session.head = slow_head
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    checker = HealthChecker(mock_factory, timeout=0.1)

    with patch(
        "src.monitoring.health.aiohttp.ClientSession", return_value=mock_session
    ):
        result = await checker.check_external_service(
            "https://example.com", "TestService"
        )

    assert result["status"] == HealthStatus.DEGRADED
    assert "timeout" in result["message"].lower()


@pytest.mark.asyncio
async def test_external_service_check_unreachable(health_checker):
    """Test external service check when service is unreachable."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def failing_head(*args, **kwargs):
        raise aiohttp.ClientError("Connection failed")
        yield  # pragma: no cover

    mock_session = MagicMock()
    mock_session.head = failing_head
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "src.monitoring.health.aiohttp.ClientSession", return_value=mock_session
    ):
        result = await health_checker.check_external_service(
            "https://example.com", "TestService"
        )

    assert result["status"] == HealthStatus.DEGRADED
    assert "check failed" in result["message"].lower()


@pytest.mark.asyncio
async def test_websocket_check_active_connections(health_checker):
    """Test WebSocket check when there are active connections."""
    mock_worker = MagicMock()
    mock_worker.connections = [MagicMock(), MagicMock(), MagicMock()]

    result = await health_checker.check_websocket_connections(mock_worker)

    assert result["status"] == HealthStatus.HEALTHY
    assert "3 active connections" in result["message"]


@pytest.mark.asyncio
async def test_websocket_check_no_connections(health_checker):
    """Test WebSocket check when there are no active connections."""
    mock_worker = MagicMock()
    mock_worker.connections = []

    result = await health_checker.check_websocket_connections(mock_worker)

    assert result["status"] == HealthStatus.DEGRADED
    assert "No active" in result["message"]


@pytest.mark.asyncio
async def test_websocket_check_worker_not_available(health_checker):
    """Test WebSocket check when worker is not available."""
    result = await health_checker.check_websocket_connections(None)

    assert result["status"] == HealthStatus.DEGRADED
    assert "not available" in result["message"].lower()


@pytest.mark.asyncio
async def test_websocket_check_worker_not_initialized(health_checker):
    """Test WebSocket check when worker is not initialized."""
    mock_worker = MagicMock(spec=[])  # No attributes

    result = await health_checker.check_websocket_connections(mock_worker)

    assert result["status"] == HealthStatus.DEGRADED
    assert "not initialized" in result["message"].lower()


@pytest.mark.asyncio
async def test_full_check_all_healthy(health_checker):
    """Test full health check when all services are healthy."""
    from contextlib import asynccontextmanager

    mock_worker = MagicMock()
    mock_worker.connections = [MagicMock()]

    @asynccontextmanager
    async def mock_head(*args, **kwargs):
        response = AsyncMock()
        response.status = 200
        yield response

    mock_session = MagicMock()
    mock_session.head = mock_head
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=None)

    with patch(
        "src.monitoring.health.aiohttp.ClientSession", return_value=mock_session
    ):
        result = await health_checker.perform_full_check(
            worker=mock_worker, bookwyrm_url="https://bookwyrm.example.com"
        )

    assert result["status"] == HealthStatus.HEALTHY
    assert "database" in result["checks"]
    assert "websocket" in result["checks"]
    assert "bookwyrm" in result["checks"]
    assert all(
        check["status"] == HealthStatus.HEALTHY for check in result["checks"].values()
    )


@pytest.mark.asyncio
async def test_full_check_degraded(health_checker):
    """Test full health check when some services are degraded."""
    mock_worker = MagicMock()
    mock_worker.connections = []  # No connections = degraded

    result = await health_checker.perform_full_check(worker=mock_worker)

    assert result["status"] == HealthStatus.DEGRADED
    assert result["checks"]["database"]["status"] == HealthStatus.HEALTHY
    assert result["checks"]["websocket"]["status"] == HealthStatus.DEGRADED


@pytest.mark.asyncio
async def test_full_check_unhealthy():
    """Test full health check when database is unhealthy."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def error_factory():
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock(side_effect=Exception("Connection failed"))
        yield session

    checker = HealthChecker(error_factory, timeout=5.0)
    result = await checker.perform_full_check()

    assert result["status"] == HealthStatus.UNHEALTHY
    assert result["checks"]["database"]["status"] == HealthStatus.UNHEALTHY


@pytest.mark.asyncio
async def test_full_check_database_only(health_checker):
    """Test full health check with only database check."""
    result = await health_checker.perform_full_check()

    assert "database" in result["checks"]
    assert "websocket" not in result["checks"]
    assert "bookwyrm" not in result["checks"]

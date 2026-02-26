"""Tests for ABS API client."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from abs_stats.client import ABSClient


@pytest.fixture
def client() -> ABSClient:
    return ABSClient(base_url="https://abs.example.com", token="test-token")


@pytest.mark.asyncio
async def test_get_me(client):
    mock_response = {"id": "user-1", "username": "test", "mediaProgress": []}
    with patch("httpx.AsyncClient.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value.__aenter__ = AsyncMock(return_value=mock_resp)
        mock_get.return_value.__aexit__ = AsyncMock(return_value=False)

        # Direct approach using httpx mock
        with patch.object(client, "_get", AsyncMock(return_value=mock_response)):
            result = await client.get_me()
            assert result["id"] == "user-1"


@pytest.mark.asyncio
async def test_get_libraries(client):
    mock_response = {"libraries": [{"id": "lib-1", "name": "Books"}]}
    with patch.object(client, "_get", AsyncMock(return_value=mock_response)):
        result = await client.get_libraries()
        assert len(result) == 1
        assert result[0]["id"] == "lib-1"


@pytest.mark.asyncio
async def test_get_all_sessions_pagination(client):
    page0 = {"sessions": [{"id": "s1"}, {"id": "s2"}], "total": 3}
    page1 = {"sessions": [{"id": "s3"}], "total": 3}

    call_count = 0

    async def mock_sessions(page, per_page):
        nonlocal call_count
        result = page0 if call_count == 0 else page1
        call_count += 1
        return result

    with patch.object(client, "get_listening_sessions", side_effect=mock_sessions):
        sessions = await client.get_all_listening_sessions()
        assert len(sessions) == 3


@pytest.mark.asyncio
async def test_auth_header(client):
    """Ensure Authorization header is set correctly."""
    assert client._headers["Authorization"] == "Bearer test-token"


@pytest.mark.asyncio
async def test_http_error_propagates(client):
    async def raise_error(*args, **kwargs):
        raise httpx.HTTPStatusError(
            "404", request=MagicMock(), response=MagicMock(status_code=404)
        )

    with (
        patch.object(client, "_get", side_effect=raise_error),
        pytest.raises(httpx.HTTPStatusError),
    ):
        await client.get_me()

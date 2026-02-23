"""Audiobookshelf authentication utilities."""

import logging

import aiohttp

from src.audiobookshelf.exceptions import AuthenticationError

logger = logging.getLogger(__name__)


async def get_or_create_http_session(
    existing_session: aiohttp.ClientSession | None,
) -> aiohttp.ClientSession:
    """
    Get existing HTTP session or create a new one.

    Args:
        existing_session: Existing session to reuse, or None.

    Returns:
        An active aiohttp ClientSession.
    """
    if existing_session is None or existing_session.closed:
        return aiohttp.ClientSession()
    return existing_session


async def login(
    base_url: str,
    username: str | None,
    password: str | None,
    api_key: str | None,
    http_session: aiohttp.ClientSession,
) -> str:
    """
    Authenticate with Audiobookshelf and get JWT token.

    If api_key is provided, uses it directly. Otherwise performs
    username/password login to obtain a token.

    Args:
        base_url: Audiobookshelf server URL.
        username: Username for login (optional if api_key provided).
        password: Password for login (optional if api_key provided).
        api_key: API key for authentication (optional).
        http_session: Active aiohttp session for HTTP requests.

    Returns:
        JWT token for authentication.

    Raises:
        AuthenticationError: If login fails or credentials are missing.
    """
    # If API key is provided, use it directly
    if api_key:
        logger.info("Using API key for Audiobookshelf authentication")
        return api_key

    # Otherwise, perform username/password login
    try:
        async with http_session.post(
            f"{base_url}/login",
            json={"username": username, "password": password},
        ) as response:
            if response.status == 200:
                data = await response.json()
                token = data.get("user", {}).get("token")
                if token is None:
                    raise AuthenticationError("No token in login response")
                logger.info("Successfully authenticated with Audiobookshelf")
                token_str: str = str(token)
                return token_str
            if response.status == 401:
                raise AuthenticationError("Invalid username or password")
            raise AuthenticationError(f"Login failed with status {response.status}")
    except aiohttp.ClientError as e:
        raise AuthenticationError(f"HTTP error during login: {e}") from e

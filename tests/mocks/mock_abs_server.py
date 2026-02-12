"""
Mock Audiobookshelf server for testing.

Provides a Socket.IO server that simulates Audiobookshelf behavior
for testing the WebSocket client.
"""

import asyncio
import logging
from typing import Any, Optional

import socketio
from aiohttp import web

logger = logging.getLogger(__name__)


class MockABSServer:
    """
    Mock Audiobookshelf server for testing.

    Simulates Socket.IO connection, authentication, and progress events.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        valid_token: str = "test-token-123",
        valid_username: str = "testuser",
        valid_password: str = "testpass",
    ) -> None:
        """
        Initialize the mock server.

        Args:
            host: Host to bind to
            port: Port to bind to
            valid_token: Valid JWT token for testing
            valid_username: Valid username for login
            valid_password: Valid password for login
        """
        self.host = host
        self.port = port
        self.valid_token = valid_token
        self.valid_username = valid_username
        self.valid_password = valid_password

        # Server components
        self.sio = socketio.AsyncServer(
            async_mode="aiohttp",
            cors_allowed_origins="*",
            logger=False,
            engineio_logger=False,
        )
        self.app = web.Application()
        self.sio.attach(self.app)

        # Server state
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self.connected_clients: list[str] = []

        # Setup routes
        self._setup_routes()
        self._setup_socketio_handlers()

    def _setup_routes(self) -> None:
        """Setup HTTP routes."""
        self.app.router.add_post("/login", self._handle_login)
        self.app.router.add_get("/api/items/{item_id}", self._handle_get_item)

    def _setup_socketio_handlers(self) -> None:
        """Setup Socket.IO event handlers."""

        @self.sio.event
        async def connect(
            sid: str, environ: dict[str, Any], auth: dict[str, Any]
        ) -> bool:
            """Handle client connection with authentication."""
            token = auth.get("token") if auth else None

            if token == self.valid_token:
                self.connected_clients.append(sid)
                logger.debug(f"Client {sid} connected with valid token")
                return True
            else:
                logger.warning(f"Client {sid} rejected: invalid token")
                return False

        @self.sio.event
        async def disconnect(sid: str) -> None:
            """Handle client disconnection."""
            if sid in self.connected_clients:
                self.connected_clients.remove(sid)
            logger.debug(f"Client {sid} disconnected")

    async def _handle_login(self, request: web.Request) -> web.Response:
        """
        Handle login requests.

        Returns JWT token if credentials are valid.
        """
        try:
            data = await request.json()
            username = data.get("username")
            password = data.get("password")

            if username == self.valid_username and password == self.valid_password:
                return web.json_response(
                    {
                        "user": {
                            "token": self.valid_token,
                            "username": username,
                            "id": "user-123",
                        }
                    }
                )
            else:
                return web.Response(status=401, text="Invalid credentials")
        except Exception as e:
            logger.error(f"Login error: {e}")
            return web.Response(status=400, text="Bad request")

    async def _handle_get_item(self, request: web.Request) -> web.Response:
        """
        Handle get library item requests.

        Returns mock metadata for library items.
        """
        # Check authentication
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            return web.Response(status=401, text="Unauthorized")

        token = auth_header.split(" ", 1)[1]
        if token != self.valid_token:
            return web.Response(status=401, text="Invalid token")

        # Get item ID
        item_id = request.match_info["item_id"]

        # Return mock metadata
        return web.json_response(
            {
                "id": item_id,
                "media": {
                    "metadata": {
                        "title": "Test Book",
                        "author": "Test Author",
                        "isbn": "1234567890",
                    },
                    "duration": 3600.0,
                },
            }
        )

    async def emit_progress_update(
        self,
        library_item_id: str,
        progress: float,
        current_time: float,
        duration: float,
        is_finished: bool = False,
    ) -> None:
        """
        Emit a progress update event to all connected clients.

        Args:
            library_item_id: ID of the library item
            progress: Progress from 0.0 to 1.0
            current_time: Current playback time in seconds
            duration: Total duration in seconds
            is_finished: Whether the book is finished
        """
        data = {
            "libraryItemId": library_item_id,
            "progress": progress,
            "currentTime": current_time,
            "duration": duration,
            "isFinished": is_finished,
        }

        await self.sio.emit("user_media_progress_updated", data)
        logger.debug(f"Emitted progress update: {data}")

    async def start(self) -> None:
        """Start the mock server."""
        self._runner = web.AppRunner(self.app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self.host, self.port)
        await self._site.start()

        # If port was 0 (dynamic), get the actual port assigned
        if self.port == 0:
            for sock in self._site._server.sockets:  # type: ignore
                self.port = sock.getsockname()[1]
                break

        logger.info(f"Mock ABS server started on http://{self.host}:{self.port}")

    async def stop(self) -> None:
        """Stop the mock server."""
        if self._site:
            await self._site.stop()

        if self._runner:
            await self._runner.cleanup()

        self.connected_clients.clear()
        logger.info("Mock ABS server stopped")

    def get_url(self) -> str:
        """Get the server URL."""
        return f"http://{self.host}:{self.port}"

    @property
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._runner is not None and self._site is not None

    async def wait_for_clients(self, count: int = 1, timeout: float = 5.0) -> bool:
        """
        Wait for a specific number of clients to connect.

        Args:
            count: Number of clients to wait for
            timeout: Maximum time to wait in seconds

        Returns:
            True if the required number of clients connected, False if timeout
        """
        start_time = asyncio.get_event_loop().time()

        while asyncio.get_event_loop().time() - start_time < timeout:
            if len(self.connected_clients) >= count:
                return True
            await asyncio.sleep(0.1)

        return False

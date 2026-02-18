"""
Unit tests for SyncWorker.

Tests worker startup, connection management, event handling, and shutdown.
"""

from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

import pytest
from cryptography.fernet import Fernet

from src.audiobookshelf.models import ProgressUpdate
from src.database.models import User
from src.worker.sync_worker import SyncWorker


@pytest.fixture
def encryption_key():
    """Generate test encryption key."""
    return Fernet.generate_key()


@pytest.fixture
def mock_settings(encryption_key):
    """Create mock settings."""
    settings = MagicMock()
    settings.abs_url = "http://audiobookshelf:8080"
    settings.bookwyrm_domain = "bookwyrm.example.com"
    settings.encryption_key = encryption_key.decode()
    settings.ws_max_reconnect_attempts = 10
    settings.min_sync_interval_seconds = 60
    settings.progress_poll_interval_seconds = 5
    return settings


@pytest.fixture
def mock_db_session():
    """Create mock database session context manager."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.get = AsyncMock()
    session.execute = AsyncMock()

    # Create async context manager
    async def get_db():
        yield session

    # Make it work as async context manager
    session_cm = MagicMock()
    session_cm.__aenter__ = AsyncMock(return_value=session)
    session_cm.__aexit__ = AsyncMock(return_value=None)

    def session_factory():
        return session_cm

    return session_factory


@pytest.fixture
def mock_user(encryption_key):
    """Create mock user with encrypted password."""
    user = MagicMock(spec=User)
    user.id = 1
    user.username = "testuser"
    user.is_active = True
    user.pause_detection_minutes = 2
    user.min_progress_change = 5

    # Encrypt passwords
    fernet = Fernet(encryption_key)
    user.abs_password = fernet.encrypt(b"abs_password")
    user.bookwyrm_username = "bw_user"
    user.bookwyrm_password = fernet.encrypt(b"bw_password")

    return user


@pytest.fixture
def mock_users(mock_user):
    """Create list of mock users."""
    return [mock_user]


@pytest.fixture
def sync_worker(mock_db_session, mock_settings):
    """Create SyncWorker instance with mocked dependencies."""
    with patch("src.worker.sync_worker.get_settings", return_value=mock_settings):
        worker = SyncWorker(mock_db_session)
        return worker


class TestSyncWorker:
    """Test SyncWorker class."""

    @pytest.mark.asyncio
    async def test_worker_starts_and_connects_all_users(
        self,
        sync_worker,
        mock_users,
        mock_db_session,
    ):
        """Test worker starts and creates connections for all active users."""
        # Mock database query to return users
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(
            return_value=MagicMock(all=MagicMock(return_value=mock_users))
        )

        # Get the session from the factory
        async with mock_db_session() as session:
            session.execute.return_value = mock_result

        # Mock AudiobookshelfClient and ProgressPoller
        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock()
            mock_client.on_progress_update = MagicMock()
            type(mock_client).is_connected = PropertyMock(return_value=True)
            from_user.return_value = mock_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            poller_class.return_value = mock_poller

            await sync_worker.start()

            assert sync_worker.running is True
            assert sync_worker.active_connections == 1
            assert 1 in sync_worker.connections
            mock_client.connect.assert_called_once()

    @pytest.mark.asyncio
    async def test_worker_handles_no_users(
        self,
        sync_worker,
        mock_db_session,
    ):
        """Test worker handles case with no active users."""
        # Mock database query to return empty list
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(
            return_value=MagicMock(all=MagicMock(return_value=[]))
        )

        async with mock_db_session() as session:
            session.execute.return_value = mock_result

        await sync_worker.start()

        assert sync_worker.running is True
        assert sync_worker.active_connections == 0

    @pytest.mark.asyncio
    async def test_worker_handles_authentication_errors(
        self,
        sync_worker,
        mock_users,
        mock_db_session,
    ):
        """Test worker handles authentication errors gracefully."""
        # Mock database query
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(
            return_value=MagicMock(all=MagicMock(return_value=mock_users))
        )

        async with mock_db_session() as session:
            session.execute.return_value = mock_result

        # Mock AudiobookshelfClient to raise auth error
        with patch(
            "src.worker.sync_worker.AudiobookshelfClient.from_user"
        ) as from_user:
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock(side_effect=Exception("Auth failed"))
            from_user.return_value = mock_client

            await sync_worker.start()

            # Worker should start but have no connections
            assert sync_worker.running is True
            assert sync_worker.active_connections == 0

    @pytest.mark.asyncio
    async def test_worker_stops_gracefully(
        self,
        sync_worker,
        mock_users,
        mock_db_session,
    ):
        """Test worker stops gracefully and closes all connections."""
        # Mock database query
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(
            return_value=MagicMock(all=MagicMock(return_value=mock_users))
        )

        async with mock_db_session() as session:
            session.execute.return_value = mock_result

        # Mock AudiobookshelfClient and ProgressPoller
        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock()
            mock_client.disconnect = AsyncMock()
            mock_client.on_progress_update = MagicMock()
            type(mock_client).is_connected = PropertyMock(return_value=True)
            from_user.return_value = mock_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            mock_poller.stop = AsyncMock()
            poller_class.return_value = mock_poller

            await sync_worker.start()
            assert sync_worker.active_connections == 1

            await sync_worker.stop()

            assert sync_worker.running is False
            assert sync_worker.active_connections == 0
            mock_client.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_worker_handles_progress_event(
        self,
        sync_worker,
        mock_user,
        mock_db_session,
    ):
        """Test worker handles progress event and calls syncer."""
        # Create progress update
        progress_update = ProgressUpdate(
            libraryItemId="abc123",
            progress=0.5,
            currentTime=1800.0,
            duration=3600.0,
            isFinished=False,
        )

        # Mock AudiobookshelfClient
        mock_abs_client = AsyncMock()
        mock_metadata = MagicMock()
        mock_metadata.id = "abc123"
        mock_metadata.title = "Test Book"
        mock_metadata.author = "Test Author"
        mock_metadata.isbn = None
        mock_metadata.asin = None
        mock_abs_client.get_library_metadata = AsyncMock(return_value=mock_metadata)

        # Mock database session to return user
        async with mock_db_session() as session:
            session.get.return_value = mock_user

        mock_bw_client = MagicMock()
        mock_bw_client.session.close = AsyncMock()
        components = {
            "bookwyrm_client": mock_bw_client,
            "book_matcher": MagicMock(),
            "pause_detector": MagicMock(),
        }

        with (
            patch.object(
                sync_worker,
                "_create_sync_components",
                AsyncMock(return_value=components),
            ),
            patch.object(
                sync_worker, "_execute_sync", AsyncMock(return_value=True)
            ) as execute_sync,
        ):
            await sync_worker._handle_progress_event(
                user_id=1,
                progress_update=progress_update,
                abs_client=mock_abs_client,
            )

            execute_sync.assert_awaited_once()
            call_args = execute_sync.call_args
            assert call_args.args[0] == 1
            assert call_args.args[2].current_time == 1800.0
            assert call_args.args[2].duration == 3600.0
            assert call_args.args[2].is_finished is False

    @pytest.mark.asyncio
    async def test_worker_handles_metadata_fetch_failure(
        self,
        sync_worker,
        mock_user,
        mock_db_session,
    ):
        """Test worker handles metadata fetch failure gracefully."""
        progress_update = ProgressUpdate(
            libraryItemId="abc123",
            progress=0.5,
            currentTime=1800.0,
            duration=3600.0,
            isFinished=False,
        )

        # Mock AudiobookshelfClient to fail metadata fetch
        mock_abs_client = AsyncMock()
        mock_abs_client.get_library_metadata = AsyncMock(
            side_effect=Exception("API error")
        )

        async with mock_db_session() as session:
            session.get.return_value = mock_user

        mock_bw_client = MagicMock()
        mock_bw_client.session.close = AsyncMock()
        components = {
            "bookwyrm_client": mock_bw_client,
            "book_matcher": MagicMock(),
            "pause_detector": MagicMock(),
        }

        with (
            patch.object(
                sync_worker,
                "_create_sync_components",
                AsyncMock(return_value=components),
            ),
            patch.object(
                sync_worker, "_execute_sync", AsyncMock(return_value=True)
            ) as execute_sync,
        ):
            await sync_worker._handle_progress_event(
                user_id=1,
                progress_update=progress_update,
                abs_client=mock_abs_client,
            )

            execute_sync.assert_awaited_once()
            abs_book = execute_sync.call_args.args[1]
            assert abs_book["title"] == "Unknown"
            assert abs_book["author"] == "Unknown"

    @pytest.mark.asyncio
    async def test_add_user(
        self,
        sync_worker,
        mock_user,
        mock_db_session,
    ):
        """Test adding a user to the worker."""
        async with mock_db_session() as session:
            session.get.return_value = mock_user

        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock()
            mock_client.on_progress_update = MagicMock()
            # Make is_connected a property that returns True
            type(mock_client).is_connected = PropertyMock(return_value=True)
            from_user.return_value = mock_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            poller_class.return_value = mock_poller

            success = await sync_worker.add_user(1)

            assert success is True
            assert sync_worker.is_user_connected(1) is True
            mock_client.connect.assert_called_once()

    @pytest.mark.asyncio
    async def test_add_user_already_connected(
        self,
        sync_worker,
        mock_user,
        mock_db_session,
    ):
        """Test adding a user that's already connected."""
        # Add user once
        async with mock_db_session() as session:
            session.get.return_value = mock_user

        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock()
            mock_client.on_progress_update = MagicMock()
            from_user.return_value = mock_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            poller_class.return_value = mock_poller

            await sync_worker.add_user(1)

            # Try to add again
            success = await sync_worker.add_user(1)

            assert success is False
            assert mock_client.connect.call_count == 1

    @pytest.mark.asyncio
    async def test_remove_user(
        self,
        sync_worker,
        mock_user,
        mock_db_session,
    ):
        """Test removing a user from the worker."""
        async with mock_db_session() as session:
            session.get.return_value = mock_user

        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_client = AsyncMock()
            mock_client.connect = AsyncMock()
            mock_client.disconnect = AsyncMock()
            mock_client.on_progress_update = MagicMock()
            # Make is_connected a property that returns True
            type(mock_client).is_connected = PropertyMock(return_value=True)
            from_user.return_value = mock_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            poller_class.return_value = mock_poller

            await sync_worker.add_user(1)
            assert sync_worker.is_user_connected(1) is True

            success = await sync_worker.remove_user(1)

            assert success is True
            assert sync_worker.is_user_connected(1) is False
            mock_client.disconnect.assert_called_once()

    @pytest.mark.asyncio
    async def test_remove_user_not_connected(
        self,
        sync_worker,
    ):
        """Test removing a user that's not connected."""
        success = await sync_worker.remove_user(999)

        assert success is False

    def test_is_user_connected(
        self,
        sync_worker,
    ):
        """Test checking if user is connected."""
        assert sync_worker.is_user_connected(1) is False

        # Add mock connection
        mock_client = MagicMock()
        mock_client.is_connected = True
        sync_worker.connections[1] = mock_client

        assert sync_worker.is_user_connected(1) is True

    def test_active_connections(
        self,
        sync_worker,
    ):
        """Test getting active connection count."""
        assert sync_worker.active_connections == 0

        # Add mock connections
        sync_worker.connections[1] = MagicMock()
        sync_worker.connections[2] = MagicMock()

        assert sync_worker.active_connections == 2

    @pytest.mark.asyncio
    async def test_worker_isolates_user_connections(
        self,
        sync_worker,
        mock_db_session,
        encryption_key,
    ):
        """Test that each user gets isolated connection."""
        # Create two users
        fernet = Fernet(encryption_key)
        user1 = MagicMock(spec=User)
        user1.id = 1
        user1.username = "user1"
        user1.is_active = True
        user1.abs_password = fernet.encrypt(b"password1")
        user1.bookwyrm_username = "bw_user1"
        user1.bookwyrm_password = fernet.encrypt(b"bw_password1")
        user1.pause_detection_minutes = 2
        user1.min_progress_change = 5

        user2 = MagicMock(spec=User)
        user2.id = 2
        user2.username = "user2"
        user2.is_active = True
        user2.abs_password = fernet.encrypt(b"password2")
        user2.bookwyrm_username = "bw_user2"
        user2.bookwyrm_password = fernet.encrypt(b"bw_password2")
        user2.pause_detection_minutes = 2
        user2.min_progress_change = 5

        users = [user1, user2]

        # Mock database query
        mock_result = MagicMock()
        mock_result.scalars = MagicMock(
            return_value=MagicMock(all=MagicMock(return_value=users))
        )

        async with mock_db_session() as session:
            session.execute.return_value = mock_result

        # Mock AudiobookshelfClient and ProgressPoller
        with (
            patch("src.worker.sync_worker.AudiobookshelfClient.from_user") as from_user,
            patch("src.worker.sync_worker.ProgressPoller") as poller_class,
        ):
            mock_clients = []

            def create_client(*args, **kwargs):
                client = AsyncMock()
                client.connect = AsyncMock()
                client.on_progress_update = MagicMock()
                type(client).is_connected = PropertyMock(return_value=True)
                mock_clients.append(client)
                return client

            from_user.side_effect = create_client

            mock_poller = AsyncMock()
            mock_poller.on_progress_update = MagicMock()
            mock_poller.start = AsyncMock()
            poller_class.return_value = mock_poller

            await sync_worker.start()

            # Verify two separate connections were created
            assert len(mock_clients) == 2
            assert sync_worker.active_connections == 2
            assert 1 in sync_worker.connections
            assert 2 in sync_worker.connections

            assert from_user.call_count == 2

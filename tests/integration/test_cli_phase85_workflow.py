"""Integration tests for Phase 8.5 CLI workflows."""

import json
import sqlite3
import tempfile
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from typing import cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Temporary working directory for integration tests."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


class TestExportData:
    """Programmatic export flow tests."""

    @pytest.mark.asyncio
    async def test_export_mappings_to_json(self, temp_dir: Path) -> None:
        from src.cli.commands.export_data import export_mappings

        output_path = temp_dir / "mappings.json"
        mock_session = AsyncMock()
        row1 = MagicMock(
            id=1,
            user_id=1,
            abs_library_item_id="abs-book-001",
            bookwyrm_book_id="12345",
            confidence_score=0.95,
            is_manual=False,
            created_at=datetime.now(UTC),
        )
        row2 = MagicMock(
            id=2,
            user_id=1,
            abs_library_item_id="abs-book-002",
            bookwyrm_book_id="12346",
            confidence_score=0.88,
            is_manual=True,
            created_at=datetime.now(UTC),
        )
        result = MagicMock()
        result.scalars.return_value.all.return_value = [row1, row2]
        mock_session.execute = AsyncMock(return_value=result)

        with patch(
            "src.cli.commands.export_data._get_db_session", return_value=mock_session
        ):
            exported = await export_mappings(str(output_path), "json", user_id=1)

        assert exported["success"] is True
        data = json.loads(output_path.read_text(encoding="utf-8"))
        assert len(data["mappings"]) == 2

    @pytest.mark.asyncio
    async def test_export_sync_logs_to_json(self, temp_dir: Path) -> None:
        from src.cli.commands.export_data import export_sync_logs

        output_path = temp_dir / "sync_logs.json"
        mock_session = AsyncMock()
        log1 = MagicMock(
            id=1,
            user_id=1,
            abs_library_item_id="abs-book-001",
            bookwyrm_book_id="12345",
            action="progress_update",
            progress=50.0,
            success=True,
            error_message=None,
            created_at=datetime.now(UTC),
        )
        log2 = MagicMock(
            id=2,
            user_id=1,
            abs_library_item_id="abs-book-002",
            bookwyrm_book_id="12346",
            action="book_created",
            progress=100.0,
            success=True,
            error_message=None,
            created_at=datetime.now(UTC),
        )
        result = MagicMock()
        result.scalars.return_value.all.return_value = [log1, log2]
        mock_session.execute = AsyncMock(return_value=result)

        with patch(
            "src.cli.commands.export_data._get_db_session", return_value=mock_session
        ):
            exported = await export_sync_logs(str(output_path), user_id=1, limit=100)

        assert exported["success"] is True
        data = json.loads(output_path.read_text(encoding="utf-8"))
        assert len(data["sync_logs"]) == 2


class TestBackupRestoreData:
    """Programmatic backup and restore flow tests."""

    @pytest.mark.asyncio
    async def test_create_database_backup(
        self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.cli.commands.backup_data import create_backup

        source_db = temp_dir / "sync.db"
        conn = sqlite3.connect(str(source_db))
        conn.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
        conn.execute("INSERT INTO books (title) VALUES ('Test Book')")
        conn.commit()
        conn.close()

        monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{source_db}")

        backup_path = temp_dir / "backup.db"
        result = await create_backup(str(backup_path), include_logs=True)

        assert result["success"] is True
        assert backup_path.exists()

    @pytest.mark.asyncio
    async def test_restore_from_backup(
        self, temp_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.cli.commands.backup_data import create_backup
        from src.cli.commands.restore_data import restore_backup

        source_db = temp_dir / "source.db"
        conn = sqlite3.connect(str(source_db))
        conn.execute("CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT)")
        conn.execute("INSERT INTO books (title) VALUES ('Restore Me')")
        conn.commit()
        conn.close()

        monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{source_db}")
        backup_path = temp_dir / "backup.db"
        created = await create_backup(str(backup_path), include_logs=True)
        assert created["success"] is True

        target_db = temp_dir / "target.db"
        monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{target_db}")
        restored = await restore_backup(str(backup_path), skip_confirm=True)

        assert restored["success"] is True
        assert target_db.exists()


class TestImportHelpers:
    """Import helper function checks."""

    @pytest.mark.asyncio
    async def test_get_existing_mappings(self, db_session) -> None:
        from src.cli.commands.import_all_books import get_existing_mappings
        from src.database.models import BookMapping, User

        user = User(
            username="import-test",
            abs_password=b"x",
            bookwyrm_username="import-test-bw",
            bookwyrm_password=b"x",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        db_session.add_all(
            [
                BookMapping(
                    user_id=user.id,
                    abs_library_item_id="abs-book-001",
                    bookwyrm_book_id="12345",
                    confidence_score=0.95,
                    is_manual=False,
                ),
                BookMapping(
                    user_id=user.id,
                    abs_library_item_id="abs-book-002",
                    bookwyrm_book_id="12346",
                    confidence_score=0.88,
                    is_manual=True,
                ),
            ]
        )
        await db_session.commit()

        existing = await get_existing_mappings(
            db_session,
            cast(int, user.id),
            ["abs-book-001", "abs-book-002", "abs-book-003"],
        )
        assert existing == {"abs-book-001", "abs-book-002"}

    def test_filter_by_period_all(self) -> None:
        from src.cli.commands.import_all_books import filter_by_period

        media_progress = [
            {"libraryItemId": "book-1", "isFinished": True},
            {"libraryItemId": "book-2", "isFinished": True},
            {"libraryItemId": "book-3", "isFinished": False},
        ]
        filtered = filter_by_period(media_progress, "all")
        assert len(filtered) == 2

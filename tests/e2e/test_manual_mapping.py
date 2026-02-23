"""
End-to-end tests for manual mapping integration.

Tests that manual mappings are used correctly in sync workflow.
"""

import pytest
from sqlalchemy import select

from src.database.models import BookMapping
from tests.e2e.conftest import create_match_result


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_manual_mapping_used_in_sync(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: User creates manual mapping, then sync event occurs.
    Expected: Worker uses manual mapping without auto-matching.
    """
    user = test_users[0]

    # Create manual mapping
    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="12345",
        confidence_score=1.0,
        is_manual=True,
    )

    # Sync progress
    success = await progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    # Verify sync succeeded
    assert success is True

    # Verify BookWyrm was updated with manual mapping
    mock_bookwyrm_client.update_progress.assert_called_once()
    call_args = mock_bookwyrm_client.update_progress.call_args
    assert call_args.kwargs["book_id"] == 12345

    # Verify no new mapping was created (manual mapping was used)
    stmt = select(BookMapping).where(BookMapping.user_id == user.id)
    result = await test_db_session.execute(stmt)
    mappings = result.scalars().all()
    assert len(mappings) == 1
    assert mappings[0].is_manual is True


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_manual_mapping_overrides_auto_match(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    mock_book_matcher,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: Manual mapping exists, auto-matching would suggest different book.
    Expected: Manual mapping takes precedence.
    """
    user = test_users[0]

    # Create manual mapping
    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="99999",  # Manual choice
        confidence_score=1.0,
        is_manual=True,
    )

    # Configure matcher to return different match
    async def different_match(abs_book):
        return create_match_result(success=True, book_id=88888, score=0.95)

    mock_book_matcher.match_book.side_effect = different_match

    # Sync progress
    success = await progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    # Verify sync succeeded
    assert success is True

    # Verify manual mapping was used (not auto-match result)
    mock_bookwyrm_client.update_progress.assert_called_once()
    call_args = mock_bookwyrm_client.update_progress.call_args
    assert call_args.kwargs["book_id"] == 99999  # Manual mapping used

    # Verify auto-matcher was NOT called (manual mapping takes precedence)
    mock_book_matcher.match_book.assert_not_called()


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_manual_mapping_completion(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: User finishes book with manual mapping.
    Expected: mark_finished called with manual mapping book ID.
    """
    user = test_users[0]

    # Create manual mapping
    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="77777",
        confidence_score=1.0,
        is_manual=True,
    )

    # Finish book
    success = await progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=3600.0,
        duration=3600.0,
        is_finished=True,
    )

    # Verify sync succeeded
    assert success is True

    # Verify mark_finished was called with manual mapping
    mock_bookwyrm_client.mark_finished.assert_called_once()
    call_args = mock_bookwyrm_client.mark_finished.call_args
    assert call_args.kwargs["book_id"] == 77777


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_manual_mapping_multiple_users_same_abs_book(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: Two users with different manual mappings for same ABS book.
    Expected: Each user's manual mapping respected independently.
    """
    user1, user2 = test_users[0], test_users[1]

    # User1 maps to BookWyrm book 11111
    await create_book_mapping(
        user_id=user1.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="11111",
        confidence_score=1.0,
        is_manual=True,
    )

    # User2 maps same ABS book to different BookWyrm book 22222
    await create_book_mapping(
        user_id=user2.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="22222",
        confidence_score=1.0,
        is_manual=True,
    )

    # Sync for user1
    success1 = await progress_syncer_fixture.sync_progress(
        user_id=user1.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success1 is True

    # Sync for user2
    success2 = await progress_syncer_fixture.sync_progress(
        user_id=user2.id,
        abs_book=sample_abs_book,
        current_time=1800.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success2 is True

    # Verify both users' manual mappings were used
    assert mock_bookwyrm_client.update_progress.call_count == 2

    # Check the calls
    calls = mock_bookwyrm_client.update_progress.call_args_list
    book_ids_called = {call.kwargs["book_id"] for call in calls}
    assert book_ids_called == {11111, 22222}


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_manual_mapping_low_confidence_score(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: Manual mapping with low confidence score (user knows best).
    Expected: Manual mapping used regardless of confidence.
    """
    user = test_users[0]

    # Create manual mapping with low confidence (user override)
    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="55555",
        confidence_score=0.0,  # Low confidence, but manual
        is_manual=True,
    )

    # Sync progress
    success = await progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    # Verify sync succeeded despite low confidence
    assert success is True

    # Verify manual mapping was used
    mock_bookwyrm_client.update_progress.assert_called_once()
    call_args = mock_bookwyrm_client.update_progress.call_args
    assert call_args.kwargs["book_id"] == 55555


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_update_manual_mapping_mid_progress(
    test_db_session,
    test_users,
    mock_bookwyrm_client,
    sample_abs_book,
):
    """
    Test: User updates manual mapping while listening to book.
    Expected: New mapping used for subsequent syncs.
    """
    from src.sync.pause_detector import PauseDetector
    from src.sync.progress_syncer import ProgressSyncer

    # Create pause detector with no min_sync_interval for this test
    pause_detector = PauseDetector(
        inactivity_threshold=120,
        progress_delta_threshold=0.05,
        min_sync_interval=0,  # No rate limiting for this test
    )

    # Create syncer with local pause detector
    from unittest.mock import AsyncMock

    from tests.e2e.conftest import mock_book_matcher

    mock_abs_client = AsyncMock()
    mock_abs_client.get_library_items = AsyncMock(return_value=[])
    mock_abs_client.get_book_metadata = AsyncMock(return_value={})

    syncer = ProgressSyncer(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        pause_detector=pause_detector,
        db_session=test_db_session,
        audiobookshelf_client=mock_abs_client,
        auto_add_threshold=0.90,
    )

    user = test_users[0]

    # Create initial manual mapping
    from src.database.models import BookMapping

    mapping = BookMapping(
        user_id=user.id,
        abs_library_item_id=sample_abs_book["id"],
        bookwyrm_book_id="33333",
        confidence_score=1.0,
        is_manual=True,
    )
    test_db_session.add(mapping)
    await test_db_session.commit()
    await test_db_session.refresh(mapping)

    # First sync at 25%
    success1 = await syncer.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success1 is True

    # Verify first sync used original mapping
    assert mock_bookwyrm_client.update_progress.call_count == 1
    first_call = mock_bookwyrm_client.update_progress.call_args_list[0]
    assert first_call.kwargs["book_id"] == 33333

    # Update mapping (user realized they mapped to wrong book)
    mapping.bookwyrm_book_id = "44444"
    await test_db_session.commit()
    await test_db_session.refresh(mapping)

    # Reset mock
    mock_bookwyrm_client.update_progress.reset_mock()

    # Second sync at 50% (after mapping change)
    success2 = await syncer.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=1800.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success2 is True

    # Verify second sync used updated mapping
    assert mock_bookwyrm_client.update_progress.call_count == 1
    second_call = mock_bookwyrm_client.update_progress.call_args_list[0]
    assert second_call.kwargs["book_id"] == 44444

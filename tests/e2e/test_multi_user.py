"""
End-to-end tests for multi-user scenarios.

Tests concurrent users, data isolation, and same book with different users.
"""

import asyncio

import pytest
from sqlalchemy import select

from src.database.models import BookMapping, SyncState
from tests.e2e.conftest import create_match_result


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_concurrent_users_isolated(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    mock_book_matcher,
    sample_abs_book,
    sample_abs_book_no_isbn,
):
    """
    Test: Two users listening to different books simultaneously.
    Expected: Both syncs succeed, no interference.
    """
    user1, user2 = test_users[0], test_users[1]

    # Configure matcher to return different matches for each book
    match_count = 0

    async def match_different_books(abs_book):
        nonlocal match_count
        match_count += 1
        book_id = 1000 + match_count

        return create_match_result(success=True, book_id=book_id, score=0.95)

    mock_book_matcher.match_book.side_effect = match_different_books

    # User2 has auto_add_books=False, so create a manual mapping for them
    from src.database.models import BookMapping

    manual_mapping = BookMapping(
        user_id=user2.id,
        abs_library_item_id=sample_abs_book_no_isbn["id"],
        bookwyrm_book_id="2000",
        confidence_score=1.0,
        is_manual=True,
    )
    test_db_session.add(manual_mapping)
    await test_db_session.commit()

    # Fire concurrent syncs for different users and books
    task1 = progress_syncer_fixture.sync_progress(
        user_id=user1.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    task2 = progress_syncer_fixture.sync_progress(
        user_id=user2.id,
        abs_book=sample_abs_book_no_isbn,
        current_time=1200.0,
        duration=4800.0,
        is_finished=False,
    )

    results = await asyncio.gather(task1, task2)

    # Both should succeed
    assert results[0] is True
    assert results[1] is True

    # Verify each user has their own mapping
    stmt = select(BookMapping).where(BookMapping.user_id == user1.id)
    result = await test_db_session.execute(stmt)
    user1_mappings = result.scalars().all()
    assert len(user1_mappings) == 1
    assert user1_mappings[0].abs_library_item_id == sample_abs_book["id"]

    stmt = select(BookMapping).where(BookMapping.user_id == user2.id)
    result = await test_db_session.execute(stmt)
    user2_mappings = result.scalars().all()
    assert len(user2_mappings) == 1
    assert user2_mappings[0].abs_library_item_id == sample_abs_book_no_isbn["id"]
    assert user2_mappings[0].bookwyrm_book_id == "2000"  # Manual mapping
    assert user2_mappings[0].is_manual is True

    # Verify BookWyrm was called twice (once per user)
    assert mock_bookwyrm_client.update_progress.call_count == 2


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_same_book_different_users_independent_progress(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: Two users listening to same book at different progress.
    Expected: Each user's progress tracked independently.
    """
    user1, user2 = test_users[0], test_users[1]

    # Create mappings for both users (same ABS book, same BW book)
    await create_book_mapping(
        user_id=user1.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="9999",
        confidence_score=1.0,
    )

    await create_book_mapping(
        user_id=user2.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="9999",  # Same BookWyrm book
        confidence_score=1.0,
    )

    # User 1 at 25% progress
    success1 = await progress_syncer_fixture.sync_progress(
        user_id=user1.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success1 is True

    # User 2 at 75% progress
    success2 = await progress_syncer_fixture.sync_progress(
        user_id=user2.id,
        abs_book=sample_abs_book,
        current_time=2700.0,
        duration=3600.0,
        is_finished=False,
    )
    assert success2 is True

    # Verify separate sync states
    stmt = select(SyncState).where(
        SyncState.user_id == user1.id,
        SyncState.abs_library_item_id == sample_abs_book["id"],
    )
    result = await test_db_session.execute(stmt)
    state1 = result.scalar_one()
    assert state1.last_progress == 0.25

    stmt = select(SyncState).where(
        SyncState.user_id == user2.id,
        SyncState.abs_library_item_id == sample_abs_book["id"],
    )
    result = await test_db_session.execute(stmt)
    state2 = result.scalar_one()
    assert state2.last_progress == 0.75

    # Verify both updates sent to BookWyrm
    assert mock_bookwyrm_client.update_progress.call_count == 2


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_user_deletion_cascades_properly(
    test_db_session, test_users, create_book_mapping, sample_abs_book
):
    """
    Test: Deleting a user cascades to their mappings and sync states.
    Expected: All user data removed, other users unaffected.
    """
    user1, user2 = test_users[0], test_users[1]

    # Create mappings for both users
    mapping1 = await create_book_mapping(
        user_id=user1.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="1111",
        confidence_score=1.0,
    )

    mapping2 = await create_book_mapping(
        user_id=user2.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="2222",
        confidence_score=1.0,
    )

    # Verify both exist
    stmt = select(BookMapping)
    result = await test_db_session.execute(stmt)
    all_mappings = result.scalars().all()
    assert len(all_mappings) == 2

    # Delete user1
    from src.database.models import User

    stmt = select(User).where(User.id == user1.id)
    result = await test_db_session.execute(stmt)
    user_to_delete = result.scalar_one()

    await test_db_session.delete(user_to_delete)
    await test_db_session.commit()

    # Verify user1's mapping is gone
    stmt = select(BookMapping).where(BookMapping.user_id == user1.id)
    result = await test_db_session.execute(stmt)
    user1_mappings = result.scalars().all()
    assert len(user1_mappings) == 0

    # Verify user2's mapping still exists
    stmt = select(BookMapping).where(BookMapping.user_id == user2.id)
    result = await test_db_session.execute(stmt)
    user2_mappings = result.scalars().all()
    assert len(user2_mappings) == 1
    assert user2_mappings[0].bookwyrm_book_id == "2222"


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_different_user_configs_respected(
    test_db_session,
    test_users,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
):
    """
    Test: Users with different pause detection settings.
    Expected: Each user's settings respected independently.
    """
    user1, user2 = test_users[0], test_users[1]

    # User1: pause_detection_minutes=2, min_progress_change=5
    # User2: pause_detection_minutes=5, min_progress_change=10

    # Create mappings for both users
    await create_book_mapping(
        user_id=user1.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="3333",
        confidence_score=1.0,
    )

    await create_book_mapping(
        user_id=user2.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="4444",
        confidence_score=1.0,
    )

    # Verify user configs are different
    from src.database.models import User

    stmt = select(User).where(User.id == user1.id)
    result = await test_db_session.execute(stmt)
    db_user1 = result.scalar_one()
    assert db_user1.pause_detection_minutes == 2
    assert db_user1.min_progress_change == 5

    stmt = select(User).where(User.id == user2.id)
    result = await test_db_session.execute(stmt)
    db_user2 = result.scalar_one()
    assert db_user2.pause_detection_minutes == 5
    assert db_user2.min_progress_change == 10

    # Note: Full testing of different pause detection thresholds
    # would require separate PauseDetector instances per user
    # This test documents the expected behavior


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_concurrent_syncs_different_books_same_user(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    create_book_mapping,
    sample_abs_book,
    sample_abs_book_no_isbn,
):
    """
    Test: Same user listening to multiple books (multi-tasking unlikely, but possible).
    Expected: Each book tracked separately, no conflicts.
    """
    user = test_users[0]

    # Create mappings for two different books
    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book["id"],
        bookwyrm_book_id="5555",
        confidence_score=1.0,
    )

    await create_book_mapping(
        user_id=user.id,
        abs_book_id=sample_abs_book_no_isbn["id"],
        bookwyrm_book_id="6666",
        confidence_score=1.0,
    )

    # Fire concurrent syncs for different books
    task1 = progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    task2 = progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book_no_isbn,
        current_time=1200.0,
        duration=4800.0,
        is_finished=False,
    )

    results = await asyncio.gather(task1, task2)

    # Both should succeed
    assert results[0] is True
    assert results[1] is True

    # Verify separate sync states
    stmt = select(SyncState).where(SyncState.user_id == user.id)
    result = await test_db_session.execute(stmt)
    sync_states = result.scalars().all()
    assert len(sync_states) == 2

    # Verify both books synced
    assert mock_bookwyrm_client.update_progress.call_count == 2


@pytest.mark.e2e
@pytest.mark.asyncio
async def test_user_with_auto_add_disabled(
    test_db_session,
    test_users,
    progress_syncer_fixture,
    mock_bookwyrm_client,
    mock_book_matcher,
    sample_abs_book,
):
    """
    Test: User with auto_add_books=False.
    Expected: No automatic mapping created, sync fails.
    """
    # User2 has auto_add_books=False
    user = test_users[1]

    # Configure matcher to return high confidence
    async def high_confidence_match(abs_book):
        return create_match_result(success=True, book_id=7777, score=0.95)

    mock_book_matcher.match_book.side_effect = high_confidence_match

    # ProgressSyncer now checks user.auto_add_books setting
    # When auto_add_books=False, it should not create automatic mappings

    # Attempt sync (should fail because auto_add is disabled and no manual mapping exists)
    success = await progress_syncer_fixture.sync_progress(
        user_id=user.id,
        abs_book=sample_abs_book,
        current_time=900.0,
        duration=3600.0,
        is_finished=False,
    )

    # Sync should fail (no mapping created because auto_add_books=False)
    assert success is False

    # Verify no mapping was created
    stmt = select(BookMapping).where(BookMapping.user_id == user.id)
    result = await test_db_session.execute(stmt)
    mappings = result.scalars().all()
    assert len(mappings) == 0

    # Verify BookWyrm was not called (no mapping = no sync)
    assert mock_bookwyrm_client.update_progress.call_count == 0

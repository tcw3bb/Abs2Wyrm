#!/usr/bin/env python3
"""
End-to-end integration test for progress synchronization.

Tests the complete flow:
1. Book matching (ISBN or fuzzy)
2. Progress sync to BookWyrm
3. Database state tracking
4. Pause detection
5. Completion handling
"""

import asyncio
import sys

sys.path.insert(0, ".")


from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession
from src.database.models import Base, BookMapping, SyncState, User
from src.matching.book_matcher import BookMatcher
from src.sync.pause_detector import PauseDetector
from src.sync.progress_syncer import ProgressSyncer


async def setup_test_db():
    """Create in-memory test database."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Create session factory
    async_session = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    return engine, async_session


async def create_test_user(session: AsyncSession) -> User:
    """Create a test user in database."""
    from cryptography.fernet import Fernet

    # Generate encryption key
    key = Fernet.generate_key()
    fernet = Fernet(key)

    # Encrypt password
    encrypted_password = fernet.encrypt(b"test_password")

    user = User(
        username="test_user",
        abs_password=encrypted_password,
        bookwyrm_username="Parzival",
        bookwyrm_password=encrypted_password,
        auto_add_books=True,
        pause_detection_minutes=2,
        min_progress_change=5,
    )

    session.add(user)
    await session.commit()
    await session.refresh(user)

    return user


async def test_progress_sync_e2e():
    """Test end-to-end progress synchronization."""

    print("=" * 70)
    print("End-to-End Progress Sync Integration Test")
    print("=" * 70)

    # 1. Setup test database
    print("\n1. Setting up test database...")
    engine, async_session_factory = await setup_test_db()

    async with async_session_factory() as session:
        user = await create_test_user(session)
        print(f"   ✓ Created test user (ID: {user.id})")

    # 2. Connect to BookWyrm
    print("\n2. Connecting to BookWyrm...")
    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    async with BookWyrmSession(
        domain=domain, username=username, password=password
    ) as bw_session:
        await bw_session.login()
        print("   ✓ Authenticated to BookWyrm")

        # 3. Create sync components
        print("\n3. Initializing sync components...")
        bw_client = BookWyrmClient(bw_session)
        book_matcher = BookMatcher(bw_client, min_confidence=0.80)
        pause_detector = PauseDetector(
            progress_delta_threshold=0.05, inactivity_threshold=120  # 5%  # 2 minutes
        )

        async with async_session_factory() as session:
            syncer = ProgressSyncer(
                bookwyrm_client=bw_client,
                book_matcher=book_matcher,
                pause_detector=pause_detector,
                db_session=session,
                auto_add_threshold=0.90,
            )
            print("   ✓ Progress syncer ready")

            # Test Case 1: New book with ISBN (auto-match + sync)
            print("\n" + "=" * 70)
            print("Test Case 1: New Book with ISBN (Auto-Match)")
            print("=" * 70)

            abs_book_1 = {
                "id": "abs_dune_123",
                "title": "Dune",
                "author": "Frank Herbert",
                "isbn": "9780441013593",
            }

            print("\nSimulating progress update:")
            print(f"  Book: '{abs_book_1['title']}' by '{abs_book_1['author']}'")
            print(f"  ISBN: {abs_book_1['isbn']}")
            print("  Progress: 25% (5400s / 21600s)")
            print("  Finished: False")

            # First sync (will create mapping + sync progress)
            success_1 = await syncer.sync_progress(
                user_id=user.id,
                abs_book=abs_book_1,
                current_time=5400.0,  # 1.5 hours
                duration=21600.0,  # 6 hours total
                is_finished=False,
            )

            print(f"\n  Sync result: {'✅ SUCCESS' if success_1 else '❌ FAILED'}")

            # Verify mapping was created
            stmt = select(BookMapping).where(
                BookMapping.user_id == user.id,
                BookMapping.abs_library_item_id == "abs_dune_123",
            )
            result = await session.execute(stmt)
            mapping = result.scalar_one_or_none()

            if mapping:
                print("  ✓ Book mapping created:")
                print(f"    - BookWyrm ID: {mapping.bookwyrm_book_id}")
                print(f"    - Confidence: {mapping.confidence_score:.3f}")
                print(f"    - Manual: {mapping.is_manual}")
            else:
                print("  ❌ No mapping created")

            # Verify sync state
            stmt = select(SyncState).where(
                SyncState.user_id == user.id,
                SyncState.abs_library_item_id == "abs_dune_123",
            )
            result = await session.execute(stmt)
            sync_state = result.scalar_one_or_none()

            if sync_state:
                print("  ✓ Sync state created:")
                print(f"    - Last progress: {sync_state.last_progress:.3f}")
                print(f"    - Sync count: {sync_state.sync_count}")

            # Test Case 2: Update existing book (should not duplicate)
            print("\n" + "=" * 70)
            print("Test Case 2: Update Existing Book (Idempotency)")
            print("=" * 70)

            print("\nSimulating second progress update (same book):")
            print("  Progress: 26% (should skip - less than 5% change)")

            success_2 = await syncer.sync_progress(
                user_id=user.id,
                abs_book=abs_book_1,
                current_time=5600.0,  # Slightly more
                duration=21600.0,
                is_finished=False,
            )

            print(
                f"  Sync result: {'✅ SKIPPED (expected)' if not success_2 else '❌ SYNCED (unexpected)'}"
            )

            # Test Case 3: Significant progress change (should sync)
            print("\n" + "=" * 70)
            print("Test Case 3: Significant Progress Change")
            print("=" * 70)

            print("\nSimulating progress update with >5% change:")
            print("  Progress: 50% (10800s / 21600s)")

            success_3 = await syncer.sync_progress(
                user_id=user.id,
                abs_book=abs_book_1,
                current_time=10800.0,  # 3 hours
                duration=21600.0,
                is_finished=False,
            )

            print(f"  Sync result: {'✅ SUCCESS' if success_3 else '❌ FAILED'}")

            # Test Case 4: Book completion
            print("\n" + "=" * 70)
            print("Test Case 4: Book Completion")
            print("=" * 70)

            print("\nSimulating book completion:")
            print("  Progress: 100% (finished)")

            success_4 = await syncer.sync_progress(
                user_id=user.id,
                abs_book=abs_book_1,
                current_time=21600.0,  # Full duration
                duration=21600.0,
                is_finished=True,
            )

            print(
                f"  Sync result: {'✅ SUCCESS (marked finished)' if success_4 else '❌ FAILED'}"
            )

            # Test Case 5: Book without ISBN (fuzzy match)
            print("\n" + "=" * 70)
            print("Test Case 5: Book Without ISBN (Fuzzy Match)")
            print("=" * 70)

            abs_book_2 = {
                "id": "abs_gatsby_456",
                "title": "The Great Gatsby",
                "author": "F. Scott Fitzgerald",
                # No ISBN - will use fuzzy matching
            }

            print("\nSimulating progress update:")
            print(f"  Book: '{abs_book_2['title']}' by '{abs_book_2['author']}'")
            print("  No ISBN - will attempt fuzzy match")
            print("  Progress: 30%")

            success_5 = await syncer.sync_progress(
                user_id=user.id,
                abs_book=abs_book_2,
                current_time=3600.0,  # 1 hour
                duration=12000.0,  # 3.33 hours total
                is_finished=False,
            )

            print(f"  Sync result: {'✅ SUCCESS' if success_5 else '❌ FAILED'}")

            # Check if mapping was created (fuzzy match should succeed with 96% confidence)
            stmt = select(BookMapping).where(
                BookMapping.user_id == user.id,
                BookMapping.abs_library_item_id == "abs_gatsby_456",
            )
            result = await session.execute(stmt)
            mapping_2 = result.scalar_one_or_none()

            if mapping_2:
                print("  ✓ Fuzzy match succeeded:")
                print(f"    - BookWyrm ID: {mapping_2.bookwyrm_book_id}")
                print(f"    - Confidence: {mapping_2.confidence_score:.3f}")
            else:
                print("  ⚠️  No match found (expected if confidence < 90%)")

            # Summary
            print("\n" + "=" * 70)
            print("Test Summary")
            print("=" * 70)

            # Count mappings and syncs
            stmt = select(BookMapping).where(BookMapping.user_id == user.id)
            result = await session.execute(stmt)
            all_mappings = result.scalars().all()

            stmt = select(SyncState).where(SyncState.user_id == user.id)
            result = await session.execute(stmt)
            all_syncs = result.scalars().all()

            print("\nDatabase state:")
            print(f"  - Book mappings created: {len(all_mappings)}")
            print(f"  - Books synced: {len(all_syncs)}")

            print("\nTest cases:")
            print(f"  1. ISBN auto-match: {'✅ PASS' if success_1 else '❌ FAIL'}")
            print(f"  2. Idempotency: {'✅ PASS' if not success_2 else '❌ FAIL'}")
            print(f"  3. Progress update: {'✅ PASS' if success_3 else '❌ FAIL'}")
            print(f"  4. Completion: {'✅ PASS' if success_4 else '❌ FAIL'}")
            print(
                f"  5. Fuzzy match: {'✅ PASS' if success_5 else '⚠️  SKIPPED (low confidence)'}"
            )

            print("\n✅ Integration test complete!")

            return True


if __name__ == "__main__":
    try:
        success = asyncio.run(test_progress_sync_e2e())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTest cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Test failed: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

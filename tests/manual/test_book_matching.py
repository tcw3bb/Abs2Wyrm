#!/usr/bin/env python3
"""
Test book matching workflow from Audiobookshelf to BookWyrm.

Demonstrates:
1. Creating authenticated BookWyrm session (with Anubis bypass)
2. Searching for books by ISBN
3. Fuzzy matching by title/author
4. Confidence scoring
5. Auto-add decisions
"""

import asyncio
import sys

sys.path.insert(0, ".")

from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession
from src.matching.book_matcher import BookMatcher


async def test_book_matching():
    """Test complete book matching workflow."""

    print("=" * 70)
    print("Book Matching Test")
    print("=" * 70)

    # Your bookwyrm.social credentials
    domain = "bookwyrm.social"
    username = "Parzival"
    password = "QMC5D2X7NSyp"

    print(f"\n1. Authenticating to {domain}...")
    async with BookWyrmSession(
        domain=domain, username=username, password=password
    ) as session:
        await session.login()
        print("   ✓ Authenticated")

        print("\n2. Creating BookWyrm client and matcher...")
        client = BookWyrmClient(session)
        matcher = BookMatcher(
            bookwyrm_client=client,
            min_confidence=0.80,  # 80% minimum confidence
            enable_title_only=False,  # Disable risky title-only matching
        )
        print("   ✓ Client and matcher ready")

        # Test Case 1: ISBN exact match
        print("\n" + "=" * 70)
        print("Test Case 1: ISBN Exact Match (High Confidence)")
        print("=" * 70)

        test_book_1 = {
            "title": "Dune",
            "author": "Frank Herbert",
            "isbn": "9780441013593",  # Real Dune ISBN
        }

        print(
            f"\nAudiobookshelf book: '{test_book_1['title']}' by '{test_book_1['author']}'"
        )
        print(f"ISBN: {test_book_1['isbn']}")

        result_1 = await matcher.match_book(test_book_1)

        print("\nMatch Result:")
        print(f"  Success: {result_1.success}")
        print(f"  Book ID: {result_1.book_id}")
        print(
            f"  Confidence: {result_1.confidence.score:.3f} ({result_1.confidence.level.value})"
        )
        print(f"  Strategy: {result_1.strategy.value}")
        print(f"  Auto-addable: {result_1.is_auto_addable()}")
        print(f"  Manual review needed: {result_1.is_manual_review_needed()}")

        if result_1.is_auto_addable():
            print("\n  ✅ Would automatically add to BookWyrm (confidence >= 90%)")
        elif result_1.is_manual_review_needed():
            print("\n  ⚠️  Would flag for manual review (confidence 80-89%)")
        else:
            print("\n  ❌ Would skip (confidence < 80%)")

        # Test Case 2: Fuzzy match (title + author, no ISBN)
        print("\n" + "=" * 70)
        print("Test Case 2: Fuzzy Match (No ISBN)")
        print("=" * 70)

        test_book_2 = {
            "title": "The Hobbit",
            "author": "J.R.R. Tolkien",
            # No ISBN - will use fuzzy matching
        }

        print(
            f"\nAudiobookshelf book: '{test_book_2['title']}' by '{test_book_2['author']}'"
        )
        print("No ISBN - will use fuzzy title/author matching")

        result_2 = await matcher.match_book(test_book_2)

        print("\nMatch Result:")
        print(f"  Success: {result_2.success}")
        print(f"  Book ID: {result_2.book_id}")
        print(
            f"  Confidence: {result_2.confidence.score:.3f} ({result_2.confidence.level.value})"
        )
        print(f"  Strategy: {result_2.strategy.value}")
        print(f"  Candidates considered: {len(result_2.candidates)}")
        print(f"  Auto-addable: {result_2.is_auto_addable()}")

        if result_2.candidates:
            print("\n  Top candidates:")
            for i, candidate in enumerate(result_2.candidates[:3], 1):
                print(
                    f"    {i}. '{candidate.title}' by '{candidate.author}' (ID: {candidate.id})"
                )

        # Test Case 3: No match (obscure book)
        print("\n" + "=" * 70)
        print("Test Case 3: No Match (Obscure/Missing Book)")
        print("=" * 70)

        test_book_3 = {
            "title": "My Very Obscure Audiobook That Definitely Does Not Exist",
            "author": "Unknown Narrator",
        }

        print(f"\nAudiobookshelf book: '{test_book_3['title']}'")

        result_3 = await matcher.match_book(test_book_3)

        print("\nMatch Result:")
        print(f"  Success: {result_3.success}")
        print(f"  Confidence: {result_3.confidence.score:.3f}")
        print(f"  Action: {result_3.confidence.action}")

        if not result_3.success:
            print("\n  ℹ️  No match found - would require manual mapping")

        # Summary
        print("\n" + "=" * 70)
        print("Summary")
        print("=" * 70)
        print("\nBook matching workflow tested successfully!")
        print("\nMatching strategies (in priority order):")
        print("  1. ISBN exact match (99% confidence)")
        print("  2. ASIN exact match (98% confidence) [not supported by BookWyrm]")
        print("  3. Fuzzy title+author match (variable 0-95% confidence)")
        print("  4. Title-only match (disabled - too risky)")
        print("\nConfidence thresholds:")
        print("  ≥ 90%: Auto-add (HIGH confidence)")
        print("  80-89%: Suggest for manual review (MEDIUM confidence)")
        print("  < 80%: Skip (LOW confidence)")
        print("\nNext steps:")
        print("  → Integrate with sync service")
        print("  → Add book to BookWyrm when auto-addable")
        print("  → Flag medium-confidence matches for manual review")
        print("  → Store mappings in database")

        return True


if __name__ == "__main__":
    try:
        success = asyncio.run(test_book_matching())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTest cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Test failed: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

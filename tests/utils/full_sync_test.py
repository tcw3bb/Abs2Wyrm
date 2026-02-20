#!/usr/bin/env python3
"""
Standalone sync test for 6 specific books with local BookWyrm.
Tests the full sync flow: connect to ABS, fetch progress, create books in BookWyrm, sync progress.
"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.audiobookshelf.client import AudiobookshelfClient
from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession

# Test configuration
ABS_URL = "https://audiobook.webbs.page"
ABS_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJrZXlJZCI6IjMxNTQ4ZjE1LTA1MDctNDU5MC05YzU2LTIyM2Y0NzQ3N2ZkZSIsIm5hbWUiOiJzdHVmZiIsInR5cGUiOiJhcGkiLCJpYXQiOjE3Njk5ODg5NjV9.0eMC0gOjEoPkS6yFrxqwT6iDHaef0vKXLSmgeBjTDmI"
BOOKWYRM_URL = "http://localhost:8081"
BOOKWYRM_USER = "absadmin"
BOOKWYRM_PASS = "TestPass123"

# Books to sync (from /tmp/test_book_ids.json)
TEST_BOOKS = [
    "3d0f1c1f-51c4-49ae-a7c7-9a79777afbbf",  # Columbus Day (finished)
    "0f6dd8b1-94c8-4f5c-b497-bb7e3ba013a1",  # SpecOps (finished)
    "ceba937b-7c85-4b4a-b9be-477897af2510",  # Paradise (finished)
    "fe01a072-cb31-492a-b6ad-1171b790ce42",  # Black Ops (finished)
    "33b6adb0-75d2-4c89-bc32-620972f3701a",  # Mavericks (finished)
    "3b2f65c4-33f7-4f06-b773-29dccf91a6bd",  # Zero Hour (in-progress: 0%)
]


async def main():
    """Run full sync test"""

    print("=" * 80)
    print("FULL SYNC TEST - Local BookWyrm POC")
    print("=" * 80)
    print(f"Started: {datetime.now().isoformat()}")
    print(f"ABS: {ABS_URL}")
    print(f"BookWyrm: {BOOKWYRM_URL}")
    print(f"Books to sync: {len(TEST_BOOKS)}")
    print()

    # Load user progress data
    print("0. Loading user progress data...")
    with open("/tmp/user_data.json") as f:
        user_data = json.load(f)

    # Create a map of libraryItemId -> progress
    progress_map = {}
    for prog in user_data.get("mediaProgress", []):
        lib_item_id = prog.get("libraryItemId")
        if lib_item_id:
            progress_map[lib_item_id] = prog
    print(f"   ✓ Loaded progress for {len(progress_map)} books\n")

    # Initialize ABS client
    print("1. Connecting to Audiobookshelf...")
    abs_client = AudiobookshelfClient(base_url=ABS_URL, api_key=ABS_TOKEN)
    await abs_client.connect()
    print("   ✓ Connected to ABS\n")

    # Initialize BookWyrm client
    print("2. Connecting to BookWyrm...")
    bw_session = BookWyrmSession(
        domain=BOOKWYRM_URL, username=BOOKWYRM_USER, password=BOOKWYRM_PASS
    )
    await bw_session.login()
    bw_client = BookWyrmClient(session=bw_session)
    print("   ✓ Connected to BookWyrm\n")

    # Process each book
    results = []

    for i, book_id in enumerate(TEST_BOOKS, 1):
        print(f"{i}. Processing {book_id}...")
        print("-" * 80)

        try:
            # Fetch individual item from ABS API
            print("   Fetching metadata from ABS...")
            session = await abs_client._get_http_session()
            headers = {"Authorization": f"Bearer {abs_client._token}"}

            async with session.get(
                f"{ABS_URL}/api/items/{book_id}", headers=headers
            ) as response:
                if response.status != 200:
                    raise ValueError(f"Failed to fetch book: HTTP {response.status}")
                item = await response.json()

            metadata = item.get("media", {}).get("metadata", {})

            # Extract book metadata
            title = metadata.get("title", "Unknown")

            # Get author name
            author_name = metadata.get("authorName") or "Unknown"
            if not author_name or author_name == "Unknown":
                authors = metadata.get("authors", [])
                if authors:
                    author_name = authors[0].get("name", "Unknown")

            asin = metadata.get("asin")
            isbn = metadata.get("isbn")
            description = metadata.get("description")
            publisher = metadata.get("publisher")
            published_year = metadata.get("publishedYear")

            print(f"   Title: {title}")
            print(f"   Author: {author_name}")
            print(f"   ASIN: {asin}")
            print(f"   ISBN: {isbn}")

            # Get progress from user data
            progress = progress_map.get(book_id)
            if progress:
                prog_pct = progress.get("progress", 0) * 100
                is_finished = progress.get("isFinished", False)
                print(f"   Progress: {prog_pct:.1f}% (Finished: {is_finished})")
            else:
                print("   Progress: No progress data")

            # Search for book in BookWyrm
            print("\n   Searching BookWyrm...")
            search_query = asin or isbn or title
            bw_books = await bw_client.search_book(search_query)

            if bw_books:
                print(f"   Found {len(bw_books)} existing book(s) in BookWyrm")
                bw_book_id = bw_books[0].id
            else:
                print("   Book not found in BookWyrm, creating...")

                # Download cover
                cover_bytes = None
                cover_path = metadata.get("coverPath") or item.get("media", {}).get(
                    "coverPath"
                )
                if cover_path:
                    try:
                        cover_result = await abs_client.get_cover_image(book_id)
                        if cover_result:
                            cover_bytes, _, _ = cover_result
                            print(f"   Downloaded cover: {len(cover_bytes)} bytes")
                    except Exception as e:
                        print(f"   Cover download failed: {e}")

                # Create book in BookWyrm
                bw_book_id = await bw_client.create_book_from_metadata(
                    title=title,
                    author=author_name,
                    isbn=isbn,
                    asin=asin,
                    description=description,
                    publishers=publisher,
                    published_date=str(published_year) if published_year else None,
                    languages="English",
                    physical_format="AudiobookFormat",
                    cover_image_bytes=cover_bytes,
                    cover_image_filename="cover.jpg" if cover_bytes else None,
                    cover_image_content_type="image/jpeg" if cover_bytes else None,
                )

                print(f"   ✓ Created in BookWyrm: ID {bw_book_id}")

            # Sync progress if applicable
            if progress and bw_book_id:
                print("\n   Syncing progress to BookWyrm...")

                if progress.get("isFinished"):
                    # Mark as finished
                    await bw_client.mark_finished(bw_book_id)
                    print("   ✓ Marked as finished in BookWyrm")
                elif progress.get("progress", 0) > 0:
                    # Update progress
                    percent = int(progress.get("progress", 0) * 100)
                    await bw_client.update_progress(bw_book_id, percent)
                    print(f"   ✓ Updated progress to {percent}%")

            results.append(
                {
                    "abs_id": book_id,
                    "bw_id": bw_book_id,
                    "title": title,
                    "status": "success",
                }
            )

            print("   ✓ Complete")

        except Exception as e:
            print(f"   ✗ ERROR: {e}")
            import traceback

            traceback.print_exc()
            results.append(
                {
                    "abs_id": book_id,
                    "bw_id": None,
                    "title": "Unknown",
                    "status": f"error: {e}",
                }
            )

        print()

    # Cleanup
    await abs_client.disconnect()
    await bw_session.close()

    # Summary
    print("=" * 80)
    print("SYNC TEST COMPLETE")
    print("=" * 80)
    print(f"Completed: {datetime.now().isoformat()}")
    print("\nResults:")

    success = sum(1 for r in results if r["status"] == "success")
    print(f"  Success: {success}/{len(results)}")
    print(f"  Failed: {len(results) - success}/{len(results)}")

    print("\nCreated Books:")
    for r in results:
        if r["status"] == "success" and r["bw_id"]:
            print(f"  - {r['title']}: http://localhost:8081/book/{r['bw_id']}")

    # Save results
    with open("/tmp/sync_test_results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("\nFull results saved to: /tmp/sync_test_results.json")


if __name__ == "__main__":
    asyncio.run(main())

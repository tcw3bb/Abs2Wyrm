#!/usr/bin/env python3
"""
Fetch full metadata from ABS for the 2 audiobooks
"""

import asyncio
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()

from src.audiobookshelf.client import AudiobookshelfClient


async def main():
    """Fetch metadata from ABS"""

    abs_url = os.getenv("ABS_URL")
    abs_token = os.getenv("DEFAULT_USER_ABS_API_KEY")

    if not abs_url or not abs_token:
        print("Error: ABS_URL and DEFAULT_USER_ABS_API_KEY must be set in .env")
        return

    abs_client = AudiobookshelfClient(base_url=abs_url, api_key=abs_token)

    print(f"Connecting to ABS at: {abs_url}\n")

    # Connect to websocket
    await abs_client.connect()
    print("✓ Connected\n")

    # Get all library items
    print("Fetching all library items...")
    items = await abs_client.get_library_items()
    print(f"✓ Found {len(items)} total items\n")

    # Search for our books
    target_asins = {
        "B0FBMNTKGW": "Defiance of the Fall 15",
        "B0DCKGQG4K": "The Path of Ascension 7",
    }

    found_books = {}

    for item in items:
        metadata = item.get("media", {}).get("metadata", {})
        asin = metadata.get("asin", "")
        title = metadata.get("title", "")

        # Check if this is one of our target books
        for target_asin, target_title in target_asins.items():
            if (
                target_asin in asin
                or target_title.split(":")[0].lower() in title.lower()
            ):
                found_books[target_asin] = item
                break

    # Display found books
    for target_asin, target_title in target_asins.items():
        print("=" * 80)
        print(f"{target_title} (ASIN: {target_asin})")
        print("=" * 80)

        if target_asin in found_books:
            item = found_books[target_asin]
            metadata = item.get("media", {}).get("metadata", {})

            print("\n✓ FOUND!")
            print(f"Item ID: {item.get('id')}")
            print("\n=== Full Metadata ===")
            print(f"Title: {metadata.get('title')}")
            print(f"Subtitle: {metadata.get('subtitle')}")

            authors = metadata.get("authors", [])
            if authors:
                author_names = [a.get("name") for a in authors]
                print(f"Authors: {', '.join(author_names)}")

            narrators = metadata.get("narrators", [])
            if narrators:
                print(f"Narrators: {', '.join(narrators)}")

            print(f"Publisher: {metadata.get('publisher')}")
            print(f"Published Year: {metadata.get('publishedYear')}")
            print(f"Language: {metadata.get('language')}")
            print(f"ISBN: {metadata.get('isbn')}")
            print(f"ASIN: {metadata.get('asin')}")

            description = metadata.get("description", "")
            if description:
                print(f"\nDescription ({len(description)} chars):")
                print(description[:300] + ("..." if len(description) > 300 else ""))

            genres = metadata.get("genres", [])
            if genres:
                print(f"\nGenres: {', '.join(genres)}")

            series_list = metadata.get("series", [])
            if series_list:
                print("\nSeries:")
                for s in series_list:
                    print(f"  - {s.get('name')} #{s.get('sequence')}")

            # Cover info
            cover_path = item.get("media", {}).get("coverPath")
            print(f"\nCover Available: {'Yes' if cover_path else 'No'}")
            if cover_path:
                print(f"Cover Path: {cover_path}")

            # Save full JSON
            output_file = f"/tmp/abs_metadata_{target_asin}.json"
            with open(output_file, "w") as f:
                json.dump(item, f, indent=2)
            print(f"\nFull JSON saved to: {output_file}")
        else:
            print("\n✗ NOT FOUND in ABS library")

        print()

    await abs_client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

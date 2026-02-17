#!/usr/bin/env python3
"""
Test script to verify Audiobookshelf API key authentication works.

Usage:
    python test_abs_connection.py
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.audiobookshelf.client import AudiobookshelfClient


async def test_connection():
    """Test connection to Audiobookshelf using API key."""

    # Your configuration
    abs_url = "https://audiobook.webbs.page"
    api_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJrZXlJZCI6IjMxNTQ4ZjE1LTA1MDctNDU5MC05YzU2LTIyM2Y0NzQ3N2ZkZSIsIm5hbWUiOiJzdHVmZiIsInR5cGUiOiJhcGkiLCJpYXQiOjE3Njk5ODg5NjV9.0eMC0gOjEoPkS6yFrxqwT6iDHaef0vKXLSmgeBjTDmI"

    print(f"Testing connection to: {abs_url}")
    print(f"Using API key: {api_key[:50]}...")

    try:
        # Create client with API key
        client = AudiobookshelfClient(
            base_url=abs_url,
            api_key=api_key,
        )

        print("\n✓ Client created successfully")

        # Try to connect (this will test the API key)
        print("\nAttempting to connect...")
        await client.connect()

        print("✓ Connected successfully!")
        print("\n✅ Audiobookshelf API key authentication works!")

        # Clean up
        await client.disconnect()

        return True

    except Exception as e:
        print(f"\n❌ Connection failed: {e}")
        print(f"\nError type: {type(e).__name__}")
        import traceback

        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = asyncio.run(test_connection())
    sys.exit(0 if success else 1)

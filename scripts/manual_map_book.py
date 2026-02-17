#!/usr/bin/env python3
"""
Manual book mapping script - creates a mapping between Audiobookshelf and BookWyrm.

Usage:
    python manual_map_book.py <abs_library_item_id> <bookwyrm_book_id>
    
Example:
    python manual_map_book.py dae3ab63-69e1-4634-84ce-64555c7129fe 1894739
"""

import asyncio
import os
import sys

sys.path.insert(0, "src")


async def create_mapping(abs_id: str, bookwyrm_id: int):
    from src.database.session import get_db
    from src.database.models import BookMapping
    from sqlalchemy import select
    
    async with get_db() as session:
        # Check if mapping already exists
        stmt = select(BookMapping).where(
            BookMapping.user_id == 1,
            BookMapping.abs_library_item_id == abs_id
        )
        result = await session.execute(stmt)
        existing = result.scalar_one_or_none()
        
        if existing:
            print(f"✗ Mapping already exists for {abs_id} → {existing.bookwyrm_book_id}")
            print(f"  Updating to new BookWyrm ID: {bookwyrm_id}")
            existing.bookwyrm_book_id = str(bookwyrm_id)
            await session.commit()
            print(f"✓ Mapping updated!")
        else:
            # Create new mapping
            mapping = BookMapping(
                user_id=1,
                abs_library_item_id=abs_id,
                bookwyrm_book_id=str(bookwyrm_id),
                confidence_score=1.0,  # Manual mapping = 100% confidence
                is_manual=True,
            )
            session.add(mapping)
            await session.commit()
            print(f"✓ Created mapping: {abs_id} → BookWyrm book {bookwyrm_id}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    
    abs_id = sys.argv[1]
    try:
        bookwyrm_id = int(sys.argv[2])
    except ValueError:
        print(f"Error: BookWyrm book ID must be a number, got: {sys.argv[2]}")
        sys.exit(1)
    
    print(f"Creating manual mapping:")
    print(f"  Audiobookshelf: {abs_id}")
    print(f"  BookWyrm: {bookwyrm_id}")
    print()
    
    asyncio.run(create_mapping(abs_id, bookwyrm_id))

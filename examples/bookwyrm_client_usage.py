"""
BookWyrm Client Usage Examples

This file demonstrates how to use the BookWyrm client for various operations.
"""

import asyncio
from src.bookwyrm.client import BookWyrmClient
from src.bookwyrm.session import BookWyrmSession


async def example_search_books():
    """Example: Search for books by title and author."""
    # Create and initialize session
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    
    # Login to BookWyrm
    await session.login()
    
    # Create client
    client = BookWyrmClient(session)
    
    # Search for books
    books = await client.search_book(
        title="The Hobbit",
        author="J.R.R. Tolkien"
    )
    
    print(f"Found {len(books)} books:")
    for book in books:
        print(f"  - {book.title} by {book.author} (ID: {book.id})")
    
    # Cleanup
    await session.close()


async def example_isbn_lookup():
    """Example: Look up a book by ISBN."""
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    await session.login()
    
    client = BookWyrmClient(session)
    
    # Look up by ISBN
    book = await client.get_book_by_isbn("9780544003415")
    
    if book:
        print(f"Found: {book.title} by {book.author}")
        print(f"Cover: {book.cover_url}")
    else:
        print("Book not found")
    
    await session.close()


async def example_track_reading_progress():
    """Example: Add book to shelf and track progress."""
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    await session.login()
    
    client = BookWyrmClient(session)
    
    book_id = 12345  # Replace with actual book ID
    
    # Add to "reading" shelf
    await client.add_to_shelf(book_id, shelf_name="reading")
    print(f"Added book {book_id} to reading shelf")
    
    # Update progress to 25%
    await client.update_progress(book_id, percentage=25)
    print(f"Updated progress to 25%")
    
    # Update progress to 50%
    await client.update_progress(book_id, percentage=50)
    print(f"Updated progress to 50%")
    
    # Mark as finished
    await client.mark_finished(book_id)
    print(f"Marked book {book_id} as finished")
    
    await session.close()


async def example_error_handling():
    """Example: Proper error handling."""
    from src.bookwyrm.exceptions import (
        SessionExpiredError,
        RateLimitError,
        AuthenticationError,
    )
    
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    
    try:
        await session.login()
        client = BookWyrmClient(session)
        
        # Try to search
        books = await client.search_book("Test Book")
        
    except AuthenticationError as e:
        print(f"Login failed: {e}")
    except SessionExpiredError as e:
        print(f"Session expired: {e}")
        # Session will auto-refresh on next request
    except RateLimitError as e:
        print(f"Rate limited, retry after {e.retry_after} seconds")
    except Exception as e:
        print(f"Unexpected error: {e}")
    finally:
        await session.close()


async def example_rate_limiting():
    """Example: Rate limiting in action."""
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    await session.login()
    
    client = BookWyrmClient(session)
    
    # The client automatically rate limits to 30 requests/minute
    # This loop will be throttled automatically
    for i in range(50):
        books = await client.search_book(f"Test {i}")
        print(f"Search {i+1}/50 completed: {len(books)} results")
    
    await session.close()


async def example_concurrent_requests():
    """Example: Making concurrent requests (respects rate limit)."""
    session = BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    )
    await session.initialize()
    await session.login()
    
    client = BookWyrmClient(session)
    
    # Create multiple search tasks
    searches = [
        "The Hobbit",
        "1984",
        "To Kill a Mockingbird",
        "Pride and Prejudice",
    ]
    
    # Run concurrently (rate limiter will throttle appropriately)
    tasks = [client.search_book(title) for title in searches]
    results = await asyncio.gather(*tasks)
    
    for title, books in zip(searches, results):
        print(f"{title}: {len(books)} results")
    
    await session.close()


async def example_with_context_manager():
    """Example: Using async context manager for automatic cleanup."""
    async with BookWyrmSession(
        domain="bookwyrm.social",
        username="your_username",
        password="your_password",
    ) as session:
        await session.login()
        client = BookWyrmClient(session)
        
        # Session automatically closes on exit
        books = await client.search_book("Test")
        print(f"Found {len(books)} books")


# Run examples (uncomment to test)
if __name__ == "__main__":
    # asyncio.run(example_search_books())
    # asyncio.run(example_isbn_lookup())
    # asyncio.run(example_track_reading_progress())
    # asyncio.run(example_error_handling())
    # asyncio.run(example_rate_limiting())
    # asyncio.run(example_concurrent_requests())
    # asyncio.run(example_with_context_manager())
    print("BookWyrm Client Usage Examples")
    print("Uncomment examples to run them")

#!/usr/bin/env python3
"""
Debug script to test book creation via the actual BookWyrm client.
"""

import asyncio
import logging
import os
import sys

# Setup path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.bookwyrm.client import BookWyrmClient
from src.config.settings import Settings
from src.database.models import User
from src.database.session import get_db_context

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def debug_create_book():
    """Test book creation using the actual client method."""
    settings = Settings()

    async with get_db_context() as session:
        # Get user from database
        from sqlalchemy import select

        result = await session.execute(select(User).where(User.id == 1))
        user = result.scalar_one_or_none()

        if not user:
            logger.error("User not found")
            return

        logger.info(f"User: {user.username}")

        # Create BookWyrm client
        client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)

        # Initialize session (this does the login and Anubis bypass)
        logger.info("Initializing BookWyrm session...")
        await client.session.initialize()

        # Actually login (initialize just creates the session, login does auth)
        logger.info("Logging in to BookWyrm...")
        try:
            csrf_token = await client.session.login()
            logger.info(
                f"Login successful! CSRF token: {csrf_token[:30] if csrf_token else 'NONE'}..."
            )
        except Exception as e:
            logger.error(f"Login failed: {e}")
            await client.session.close()
            return

        # Check what cookies we have
        logger.info("=" * 60)
        logger.info("COOKIES IN SESSION:")
        logger.info("=" * 60)
        if client.session._session and client.session._session.cookie_jar:
            for cookie in client.session._session.cookie_jar:
                logger.info(
                    f"  {cookie.key}: {cookie.value[:50]}... (domain={cookie.get('domain', 'N/A')}, path={cookie.get('path', 'N/A')})"
                )
        else:
            logger.warning("  No cookies in session!")

        # Test the actual create_book_from_metadata method
        logger.info("=" * 60)
        logger.info("Testing create_book_from_metadata()...")
        logger.info("=" * 60)

        # Use a unique title to avoid duplicates
        import time

        test_title = f"DEBUG TEST BOOK {int(time.time())} - PLEASE DELETE"

        try:
            book_id = await client.create_book_from_metadata(
                title=test_title,
                author="Test Author Debug",
                description="This is a test book created by the debug script. Please delete it.",
            )
            logger.info(f"SUCCESS! Book created with ID: {book_id}")
            logger.info(f"Book URL: https://{settings.bookwyrm_domain}/book/{book_id}")
        except Exception as e:
            logger.exception(f"Failed to create book: {e}")

        # Cleanup
        await client.session.close()


if __name__ == "__main__":
    asyncio.run(debug_create_book())

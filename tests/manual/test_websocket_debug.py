#!/usr/bin/env python3
"""
Debug script to test Audiobookshelf WebSocket connection and event listening.
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.models import ProgressUpdate
from src.database.encryption import decrypt_password
from src.database.session import get_db
from src.database.models import User
from sqlalchemy import select

# Enable debug logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def progress_callback(update: ProgressUpdate):
    """Callback for progress updates."""
    logger.info(f"🎧 PROGRESS UPDATE RECEIVED!")
    logger.info(f"   Library Item ID: {update.library_item_id}")
    logger.info(f"   Progress: {update.progress * 100:.2f}%")
    logger.info(f"   Current Time: {update.current_time}s")
    logger.info(f"   Duration: {update.duration}s")
    logger.info(f"   Is Finished: {update.is_finished}")


async def main():
    """Main debug function."""
    logger.info("Starting Audiobookshelf WebSocket debug test")
    
    # Get configuration from environment
    abs_url = os.getenv("ABS_URL")
    if not abs_url:
        logger.error("ABS_URL not set in environment!")
        return
    
    logger.info(f"Audiobookshelf URL: {abs_url}")
    
    # Get user from database
    async with get_db() as session:
        stmt = select(User).where(User.id == 1)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            logger.error("No user found in database!")
            return
        
        logger.info(f"Found user: {user.username} (ID: {user.id})")
        
        # Decrypt API key
        if not user.abs_api_key:
            logger.error("User has no Audiobookshelf API key!")
            return
        
        try:
            api_key = decrypt_password(bytes(user.abs_api_key))
            logger.info(f"API key decrypted successfully (length: {len(api_key)})")
        except Exception as e:
            logger.error(f"Failed to decrypt API key: {e}")
            return
    
    # Create client
    logger.info("Creating Audiobookshelf client...")
    client = AudiobookshelfClient(
        base_url=abs_url,
        api_key=api_key
    )
    
    # Register callback
    client.on_progress_update(progress_callback)
    logger.info("Registered progress callback")
    
    # Connect
    try:
        logger.info("Connecting to WebSocket...")
        await client.connect()
        logger.info("✅ Connected successfully!")
        
        # Wait for events (with periodic heartbeat)
        logger.info("Listening for progress updates... (press Ctrl+C to stop)")
        logger.info("🎵 Play or resume an audiobook in Audiobookshelf now!")
        
        for i in range(300):  # 5 minutes
            await asyncio.sleep(1)
            if i % 10 == 0:
                logger.debug(f"Still listening... ({i}s elapsed)")
        
        logger.info("Timeout reached")
        
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    
    finally:
        logger.info("Disconnecting...")
        await client.disconnect()
        logger.info("Disconnected")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")

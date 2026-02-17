#!/usr/bin/env python3
"""
Debug script to listen for ALL Socket.IO events from Audiobookshelf.
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

import socketio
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


async def main():
    """Main debug function."""
    logger.info("Starting Audiobookshelf ALL EVENTS listener")
    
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
            logger.info(f"API key decrypted successfully")
        except Exception as e:
            logger.error(f"Failed to decrypt API key: {e}")
            return
    
    # Create Socket.IO client with catch-all handler
    sio = socketio.AsyncClient(
        logger=True,
        engineio_logger=True,
    )
    
    # Generic handler for ALL events
    @sio.event
    async def connect():
        logger.info("✅ CONNECTED TO AUDIOBOOKSHELF!")
    
    @sio.event
    async def disconnect():
        logger.warning("❌ DISCONNECTED FROM AUDIOBOOKSHELF!")
    
    @sio.event
    async def connect_error(data):
        logger.error(f"❌ CONNECTION ERROR: {data}")
    
    # Catch-all handler for any event
    @sio.on('*')
    async def catch_all(event, data):
        logger.info(f"🎯 EVENT RECEIVED: {event}")
        logger.info(f"   Data: {data}")
    
    # Connect
    try:
        logger.info("Connecting to WebSocket...")
        await sio.connect(
            abs_url,
            auth={"token": api_key},
            transports=["websocket"],
        )
        
        # Wait for events
        logger.info("🎵 Connected! Play or resume an audiobook now...")
        logger.info("Listening for ALL events for 120 seconds...")
        
        await asyncio.sleep(120)
        
        logger.info("Timeout reached")
        
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
    
    finally:
        logger.info("Disconnecting...")
        await sio.disconnect()
        logger.info("Disconnected")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")

#!/usr/bin/env python3
"""
Manually trigger execution for all approved book_create_requests.
This is needed when requests are approved via direct SQL instead of through the API.
"""

import asyncio
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import select

from src.api.book_create import _execute_approved_request
from src.database.models import BookCreateRequest
from src.database.session import AsyncSessionLocal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def trigger_all_approved() -> None:
    """Find all approved requests and trigger execution."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(BookCreateRequest).where(
                BookCreateRequest.status == "approved",
                BookCreateRequest.bookwyrm_book_id.is_(None),
            )
        )
        approved_requests = result.scalars().all()

        logger.info(f"Found {len(approved_requests)} approved requests to execute")

        if not approved_requests:
            logger.info("No approved requests to process")
            return

        # Execute them one at a time to respect rate limits
        for i, req in enumerate(approved_requests, 1):
            logger.info(f"Processing request {i}/{len(approved_requests)}: ID={req.id}")
            try:
                await _execute_approved_request(req.id)
                logger.info(f"✓ Request {req.id} executed successfully")
            except Exception as e:
                logger.error(f"✗ Request {req.id} failed: {e}")

            # Brief delay between executions to avoid overwhelming BookWyrm
            if i < len(approved_requests):
                await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(trigger_all_approved())

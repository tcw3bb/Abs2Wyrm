"""Callback utilities for Audiobookshelf event handling."""

import asyncio
import logging
from collections.abc import Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def invoke_callbacks(
    callbacks: list[Callable[[T], None]],
    data: T,
    context: str = "callback",
) -> None:
    """
    Invoke all registered callbacks with the given data.

    Handles both sync and async callbacks, catches and logs errors
    without stopping execution of other callbacks.

    Args:
        callbacks: List of callback functions to invoke.
        data: Data to pass to each callback.
        context: Context string for error logging.
    """
    for callback in callbacks:
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(data)
            else:
                callback(data)
        except Exception as e:
            callback_name = getattr(callback, "__name__", "unknown")
            logger.error(
                f"Error in {context} {callback_name}: {e}",
                exc_info=True,
            )

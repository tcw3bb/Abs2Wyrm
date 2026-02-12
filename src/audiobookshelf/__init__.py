"""
Audiobookshelf client module for connecting to Audiobookshelf API.

This module provides WebSocket and REST API clients for interacting
with Audiobookshelf servers.
"""

from src.audiobookshelf.client import AudiobookshelfClient
from src.audiobookshelf.exceptions import (
    AudiobookshelfError,
    AuthenticationError,
    RateLimitError,
    WebSocketError,
)
from src.audiobookshelf.models import LibraryMetadata, ProgressUpdate

__all__ = [
    "AudiobookshelfClient",
    "AudiobookshelfError",
    "AuthenticationError",
    "WebSocketError",
    "RateLimitError",
    "ProgressUpdate",
    "LibraryMetadata",
]

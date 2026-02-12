"""
Authentication module for API key-based authentication.

Provides models, middleware, and dependencies for securing FastAPI endpoints.
"""

from src.auth.dependencies import get_current_user, require_scope
from src.auth.middleware import verify_api_key
from src.auth.models import ApiKey
from src.auth.utils import (
    cleanup_expired_keys,
    create_api_key,
    list_user_api_keys,
    revoke_api_key,
    rotate_api_key,
)

__all__ = [
    "ApiKey",
    "verify_api_key",
    "get_current_user",
    "require_scope",
    "create_api_key",
    "list_user_api_keys",
    "revoke_api_key",
    "cleanup_expired_keys",
    "rotate_api_key",
]

"""
API endpoints package.
"""

from .book_create import router as book_create_router
from .book_utils import router as book_utils_router
from .dashboard import router as dashboard_router
from .health import router as health_router
from .helpers import handle_db_errors
from .mappings import router as mappings_router
from .users import router as users_router

__all__ = [
    "book_create_router",
    "book_utils_router",
    "dashboard_router",
    "health_router",
    "mappings_router",
    "users_router",
    "handle_db_errors",
]

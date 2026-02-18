"""
Example FastAPI routes demonstrating API key authentication usage.

These examples show how to integrate the authentication system into
your FastAPI application endpoints.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from src.auth import get_current_user, require_scope, verify_api_key
from src.database.models import User

# Create router for examples
router = APIRouter(prefix="/api/v1", tags=["examples"])


# Example 1: Basic authentication - require valid API key
@router.get("/me")
async def get_current_user_info(
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get information about the currently authenticated user.

    Requires:
        - Valid API key in X-API-Key header

    Returns:
        User information (without sensitive fields)
    """
    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


# Example 2: Access auth context directly
@router.get("/auth-info")
async def get_auth_info(auth: dict = Depends(verify_api_key)) -> dict[str, Any]:
    """
    Get authentication context information.

    Requires:
        - Valid API key in X-API-Key header

    Returns:
        Authentication context with user_id, scopes, and api_key_id
    """
    return {
        "user_id": auth["user_id"],
        "scopes": auth["scopes"],
        "api_key_id": auth["api_key_id"],
        "message": "Authentication successful",
    }


# Example 3: Require specific scope
@router.get("/books")
async def list_books(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """
    List books (read-only operation).

    Requires:
        - Valid API key in X-API-Key header
        - No specific scope required (basic access)

    Returns:
        List of books
    """
    return {
        "user_id": user.id,
        "books": [
            {"id": 1, "title": "Example Book 1"},
            {"id": 2, "title": "Example Book 2"},
        ],
    }


@router.post("/books", dependencies=[Depends(require_scope("books:write"))])
async def create_book(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """
    Create a new book (write operation).

    Requires:
        - Valid API key in X-API-Key header
        - 'books:write' scope

    Returns:
        Created book information
    """
    return {
        "user_id": user.id,
        "message": "Book created successfully",
        "book_id": 123,
    }


@router.delete("/books/{book_id}", dependencies=[Depends(require_scope("books:write"))])
async def delete_book(
    book_id: int, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    """
    Delete a book.

    Requires:
        - Valid API key in X-API-Key header
        - 'books:write' scope

    Returns:
        Deletion confirmation
    """
    return {
        "user_id": user.id,
        "message": f"Book {book_id} deleted successfully",
    }


# Example 4: Multiple scope checks
@router.post("/admin/users", dependencies=[Depends(require_scope("admin"))])
async def create_user(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """
    Create a new user (admin-only operation).

    Requires:
        - Valid API key in X-API-Key header
        - 'admin' scope

    Returns:
        Created user information
    """
    return {
        "admin_user_id": user.id,
        "message": "User created successfully",
    }


# Example 5: Custom scope validation
class SyncRequest(BaseModel):
    library_item_id: str
    progress: float


@router.post("/sync")
async def trigger_sync(
    request: SyncRequest,
    auth: dict = Depends(verify_api_key),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Trigger a sync operation with custom scope logic.

    Requires:
        - Valid API key in X-API-Key header
        - Either 'sync:manage' or 'admin' scope

    Returns:
        Sync operation result
    """
    scopes = auth["scopes"]

    # Custom scope validation
    if "sync:manage" not in scopes and "admin" not in scopes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires 'sync:manage' or 'admin' scope",
        )

    return {
        "user_id": user.id,
        "message": "Sync triggered successfully",
        "library_item_id": request.library_item_id,
        "progress": request.progress,
    }


# Example 6: Optional authentication
@router.get("/public/stats")
async def get_public_stats(auth: dict | None = None) -> dict[str, Any]:
    """
    Get public statistics (authentication optional).

    Note: This is an advanced pattern. By default, all routes should
    require authentication. Use this pattern only for truly public endpoints
    that provide enhanced data for authenticated users.

    Returns:
        Public statistics, with extra data if authenticated
    """
    # This is just an example - in practice, you'd implement optional auth differently
    # FastAPI doesn't support optional dependencies this way
    return {
        "public_data": "Available to everyone",
        "total_books": 1000,
        "authenticated": auth is not None,
    }


# Example 7: Combining authentication with other dependencies
async def get_book_or_404(book_id: int) -> dict:
    """Dependency that fetches a book or raises 404."""
    # In real code, query database
    if book_id == 999:
        raise HTTPException(status_code=404, detail="Book not found")
    return {"id": book_id, "title": f"Book {book_id}"}


@router.get("/books/{book_id}")
async def get_book(
    book: dict = Depends(get_book_or_404),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get a specific book.

    Demonstrates combining authentication with other dependencies.

    Requires:
        - Valid API key in X-API-Key header

    Returns:
        Book information
    """
    return {
        "user_id": user.id,
        "book": book,
    }


# Example 8: Scope-based response filtering
@router.get("/admin/logs")
async def get_logs(auth: dict = Depends(verify_api_key)) -> dict[str, Any]:
    """
    Get system logs with different detail levels based on scopes.

    Requires:
        - Valid API key in X-API-Key header
        - Different data returned based on scopes

    Returns:
        Logs (filtered by permission level)
    """
    scopes = auth["scopes"]

    # Base logs available to all authenticated users
    logs = [
        {"timestamp": "2024-01-01", "level": "INFO", "message": "System started"},
    ]

    # Add detailed logs for admin scope
    if "admin" in scopes:
        logs.append(
            {
                "timestamp": "2024-01-01",
                "level": "DEBUG",
                "message": "Detailed debug information",
            }
        )

    # Add sensitive logs for audit scope
    if "audit" in scopes:
        logs.append(
            {
                "timestamp": "2024-01-01",
                "level": "AUDIT",
                "message": "User authentication event",
            }
        )

    return {"logs": logs, "scopes": scopes}

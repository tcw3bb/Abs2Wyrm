"""
API layer exceptions.

Custom exception classes for API-specific errors including validation,
authorization, resource management, and conflict handling.
"""


class APIError(Exception):
    """
    Base exception for all API layer errors.

    This is the parent class for all API-related exceptions.
    Catch this to handle any API error generically.

    When raised:
        Any error originating from the API layer that doesn't fit
        a more specific exception type.

    What to do:
        - Log the error with context
        - Return appropriate HTTP status code (500 Internal Server Error)
        - Provide user-friendly error message

    Example:
        >>> try:
        ...     process_request()
        ... except APIError as e:
        ...     logger.error(f"API error: {e}")
        ...     return {"error": "Internal server error"}, 500
    """


class ValidationError(APIError):
    """
    Request validation failed.

    Raised when request data fails validation rules (Pydantic schema,
    custom validators, business logic constraints).

    When raised:
        - Missing required fields
        - Invalid field types or formats
        - Values outside allowed ranges
        - Failed business logic validation

    What to do:
        - Return 400 Bad Request status
        - Include specific validation errors in response
        - Log for debugging (not error level unless suspicious)

    Example:
        >>> if not user_data.get("email"):
        ...     raise ValidationError("Email is required")
        >>> # FastAPI response: 400 {"detail": "Email is required"}
    """


class AuthorizationError(APIError):
    """
    User not authorized for resource.

    Raised when authenticated user lacks permission to access
    or modify a specific resource (different from authentication failure).

    When raised:
        - User tries to access another user's data
        - User tries to modify protected resources
        - User lacks required role/permission

    What to do:
        - Return 403 Forbidden status
        - Log security event (potential attack)
        - Do NOT reveal existence of resource (security)

    Example:
        >>> if mapping.user_id != current_user.id:
        ...     raise AuthorizationError("Not authorized to access this mapping")
        >>> # FastAPI response: 403 {"detail": "Forbidden"}
    """


class ResourceNotFoundError(APIError):
    """
    Requested resource not found.

    Raised when a resource referenced by ID or key does not exist
    in the database or external system.

    When raised:
        - User/mapping/book ID not found
        - Referenced entity was deleted
        - Invalid ID format resolved to no results

    What to do:
        - Return 404 Not Found status
        - Log if unexpected (may indicate data consistency issue)
        - Provide helpful message without exposing internals

    Example:
        >>> user = await session.get(User, user_id)
        >>> if not user:
        ...     raise ResourceNotFoundError(f"User {user_id} not found")
        >>> # FastAPI response: 404 {"detail": "User 123 not found"}
    """


class ConflictError(APIError):
    """
    Resource conflict (duplicate, concurrent modification).

    Raised when operation would violate uniqueness constraints
    or when concurrent modifications cause conflicts.

    When raised:
        - Duplicate key/unique constraint violation
        - Optimistic locking failure
        - Resource already exists with same identifier
        - Race condition between concurrent requests

    What to do:
        - Return 409 Conflict status
        - Provide clear explanation of conflict
        - Suggest resolution (e.g., use existing resource)
        - Log if indicating data integrity issue

    Example:
        >>> existing = await get_mapping(abs_id, bw_id)
        >>> if existing:
        ...     raise ConflictError(
        ...         f"Mapping already exists for ABS {abs_id} and BW {bw_id}"
        ...     )
        >>> # FastAPI response: 409 {"detail": "Mapping already exists..."}
    """

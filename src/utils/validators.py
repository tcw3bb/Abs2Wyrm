"""
Input validation utilities for API endpoints.

Provides reusable validation functions for path parameters and other inputs.
"""

from fastapi import Path


def validate_user_id(
    user_id: int = Path(..., gt=0, le=2147483647, description="User ID")
) -> int:
    """
    Validated user ID path parameter.

    Args:
        user_id: User ID from path (positive integer, max PostgreSQL INT)

    Returns:
        Validated user ID

    Raises:
        ValidationError: If user_id is invalid (negative, zero, or too large)
    """
    return user_id


def validate_mapping_id(
    mapping_id: int = Path(..., gt=0, le=2147483647, description="Mapping ID")
) -> int:
    """
    Validated mapping ID path parameter.

    Args:
        mapping_id: Mapping ID from path (positive integer, max PostgreSQL INT)

    Returns:
        Validated mapping ID

    Raises:
        ValidationError: If mapping_id is invalid (negative, zero, or too large)
    """
    return mapping_id

"""
Password validation utilities with comprehensive security requirements.

Enforces strong password policies to prevent weak credentials.
"""

import re
from typing import Optional


# Common weak passwords (small subset for demonstration)
COMMON_PASSWORDS = {
    "password",
    "password123",
    "12345678",
    "qwerty123",
    "abc123456",
    "password1",
    "123456789",
    "12345678910",
    "admin123456",
    "letmein123",
}


class PasswordValidationError(ValueError):
    """Exception raised for password validation failures."""

    pass


def validate_password_strength(password: str) -> tuple[bool, Optional[str]]:
    """
    Validate password meets security requirements.

    Requirements:
    - Minimum 12 characters
    - At least 1 uppercase letter
    - At least 1 lowercase letter
    - At least 1 number
    - At least 1 special character
    - Not in common passwords list

    Args:
        password: Password to validate

    Returns:
        Tuple of (is_valid, error_message)
        - If valid: (True, None)
        - If invalid: (False, "descriptive error message")

    Example:
        >>> validate_password_strength("Weak123")
        (False, "Password must be at least 12 characters long")

        >>> validate_password_strength("StrongP@ssw0rd!")
        (True, None)
    """
    # Check minimum length
    if len(password) < 12:
        return False, "Password must be at least 12 characters long"

    # Check for uppercase letter
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter"

    # Check for lowercase letter
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter"

    # Check for digit
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number"

    # Check for special character
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?`~]", password):
        return (
            False,
            "Password must contain at least one special character (!@#$%^&* etc.)",
        )

    # Check against common passwords (case-insensitive)
    if password.lower() in COMMON_PASSWORDS:
        return False, "Password is too common. Please choose a more unique password"

    return True, None


def validate_password(password: str) -> str:
    """
    Validate password and raise exception if invalid.

    Use this function in Pydantic field validators.

    Args:
        password: Password to validate

    Returns:
        The password if valid

    Raises:
        PasswordValidationError: If password doesn't meet requirements

    Example:
        from pydantic import BaseModel, field_validator

        class UserCreate(BaseModel):
            password: str

            @field_validator("password")
            @classmethod
            def check_password_strength(cls, v: str) -> str:
                return validate_password(v)
    """
    is_valid, error_message = validate_password_strength(password)
    if not is_valid:
        raise PasswordValidationError(error_message)
    return password

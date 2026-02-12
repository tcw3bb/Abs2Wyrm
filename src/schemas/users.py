"""
User API request/response schemas.

Provides Pydantic models for user management endpoints with
validation rules and response serialization.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from src.utils.password_validator import validate_password


class UserCreateRequest(BaseModel):
    """
    Request schema for creating a new user.

    Attributes:
        username: Audiobookshelf username (1-255 chars).
        abs_password: Audiobookshelf password (optional if abs_api_key provided).
        abs_api_key: Audiobookshelf API key/token (optional if abs_password provided).
        bookwyrm_username: BookWyrm username (1-255 chars).
        bookwyrm_password: BookWyrm password (12-128 chars, must meet security requirements).
        bookwyrm_domain: BookWyrm instance domain (optional, 1-255 chars).
    """

    username: str = Field(
        min_length=1, max_length=255, description="Audiobookshelf username"
    )
    abs_password: Optional[str] = Field(
        None,
        min_length=12,
        max_length=128,
        description="Audiobookshelf password (required if not using abs_api_key)",
    )
    abs_api_key: Optional[str] = Field(
        None,
        min_length=20,
        max_length=1024,
        description="Audiobookshelf API key/token (alternative to abs_password)",
    )
    bookwyrm_username: str = Field(
        min_length=1, max_length=255, description="BookWyrm username"
    )
    bookwyrm_password: str = Field(
        min_length=12,
        max_length=128,
        description="BookWyrm password (min 12 chars, requires uppercase, lowercase, number, special char)",
    )
    bookwyrm_domain: Optional[str] = Field(
        None, min_length=1, max_length=255, description="BookWyrm instance domain"
    )

    @field_validator("abs_password")
    @classmethod
    def validate_abs_password_strength(cls, v: Optional[str]) -> Optional[str]:
        """Validate ABS password if provided."""
        if v is not None:
            return validate_password(v)
        return v

    @field_validator("bookwyrm_password")
    @classmethod
    def validate_bookwyrm_password_strength(cls, v: str) -> str:
        """
        Validate password meets security requirements.

        Requirements:
        - Minimum 12 characters
        - At least 1 uppercase letter
        - At least 1 lowercase letter
        - At least 1 number
        - At least 1 special character
        - Not a common password

        Args:
            v: Password to validate

        Returns:
            Validated password

        Raises:
            ValueError: If password doesn't meet requirements
        """
        return validate_password(v)

    @model_validator(mode="after")
    def validate_abs_auth(self) -> "UserCreateRequest":
        """Ensure either abs_password or abs_api_key is provided."""
        if not self.abs_password and not self.abs_api_key:
            raise ValueError("Either abs_password or abs_api_key must be provided")
        return self

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "username": "audiobook_user",
                "abs_api_key": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                "bookwyrm_username": "bookwyrm_user",
                "bookwyrm_password": "another_secure_password_456",
            }
        }
    )


class UserUpdateRequest(BaseModel):
    """
    Request schema for updating an existing user.

    All fields are optional to support partial updates.

    Attributes:
        username: Audiobookshelf username (1-255 chars if provided).
        abs_password: Audiobookshelf password (12-128 chars if provided, must meet security requirements).
        bookwyrm_username: BookWyrm username (1-255 chars if provided).
        bookwyrm_password: BookWyrm password (12-128 chars if provided, must meet security requirements).
        is_active: Whether the user account is active.
    """

    username: Optional[str] = Field(
        None, min_length=1, max_length=255, description="Audiobookshelf username"
    )
    abs_password: Optional[str] = Field(
        None,
        min_length=12,
        max_length=128,
        description="Audiobookshelf password (min 12 chars, requires uppercase, lowercase, number, special char)",
    )
    bookwyrm_username: Optional[str] = Field(
        None, min_length=1, max_length=255, description="BookWyrm username"
    )
    bookwyrm_password: Optional[str] = Field(
        None,
        min_length=12,
        max_length=128,
        description="BookWyrm password (min 12 chars, requires uppercase, lowercase, number, special char)",
    )
    is_active: Optional[bool] = Field(None, description="User account status")

    @field_validator("abs_password", "bookwyrm_password")
    @classmethod
    def validate_password_strength(cls, v: Optional[str]) -> Optional[str]:
        """
        Validate password meets security requirements if provided.

        Args:
            v: Password to validate (or None for partial updates)

        Returns:
            Validated password or None

        Raises:
            ValueError: If password doesn't meet requirements
        """
        if v is not None:
            return validate_password(v)
        return v

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "username": "new_username",
                "bookwyrm_username": "new_bookwyrm_username",
                "is_active": True,
            }
        }
    )


class UserResponse(BaseModel):
    """
    Response schema for user data.

    NEVER includes encrypted passwords or session data for security.

    Attributes:
        id: User ID (positive integer).
        username: Audiobookshelf username (max 255 chars).
        bookwyrm_username: BookWyrm username (max 255 chars).
        is_active: Whether the user account is active.
        created_at: Account creation timestamp.
        updated_at: Last update timestamp.
    """

    id: int = Field(gt=0, description="User ID")
    username: str = Field(max_length=255, description="Audiobookshelf username")
    bookwyrm_username: str = Field(max_length=255, description="BookWyrm username")
    is_active: bool = Field(description="User account status")
    created_at: datetime = Field(description="Account creation timestamp")
    updated_at: datetime = Field(description="Last update timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "username": "audiobook_user",
                "bookwyrm_username": "bookwyrm_user",
                "is_active": True,
                "created_at": "2026-02-10T12:00:00Z",
                "updated_at": "2026-02-10T12:00:00Z",
            }
        },
    )

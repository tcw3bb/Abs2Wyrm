"""
Data models for Audiobookshelf client.

Defines Pydantic models for validating and parsing data from
Audiobookshelf API and WebSocket events.
"""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ProgressUpdate(BaseModel):
    """
    Progress update event from Audiobookshelf.

    Received via WebSocket when a user's audiobook progress changes.
    """

    library_item_id: str = Field(
        ...,
        alias="libraryItemId",
        description="Unique ID of the library item",
    )
    progress: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Progress as percentage (0.0 to 1.0)",
    )
    current_time: float = Field(
        ...,
        alias="currentTime",
        ge=0.0,
        description="Current playback time in seconds",
    )
    duration: float = Field(
        ...,
        gt=0.0,
        description="Total duration in seconds",
    )
    is_finished: bool = Field(
        ...,
        alias="isFinished",
        description="Whether the audiobook is marked as finished",
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="Timestamp when event was received",
    )
    started_at: int | None = Field(
        default=None,
        alias="startedAt",
        description="Timestamp (milliseconds) when book was started",
    )
    finished_at: int | None = Field(
        default=None,
        alias="finishedAt",
        description="Timestamp (milliseconds) when book was finished",
    )

    model_config = {"populate_by_name": True}

    @field_validator("progress")
    @classmethod
    def validate_progress(cls, v: float) -> float:
        """Ensure progress is between 0.0 and 1.0."""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"Progress must be between 0.0 and 1.0, got {v}")
        return v

    @field_validator("current_time")
    @classmethod
    def validate_current_time(cls, v: float) -> float:
        """Ensure current time is non-negative."""
        if v < 0:
            raise ValueError(f"Current time must be non-negative, got {v}")
        return v

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, v: float) -> float:
        """Ensure duration is positive."""
        if v <= 0:
            raise ValueError(f"Duration must be positive, got {v}")
        return v

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"ProgressUpdate(library_item_id={self.library_item_id!r}, "
            f"progress={self.progress:.2%}, "
            f"current_time={self.current_time:.1f}s, "
            f"duration={self.duration:.1f}s, "
            f"is_finished={self.is_finished})"
        )


class LibraryMetadata(BaseModel):
    """
    Metadata for an audiobook from Audiobookshelf library.

    Contains information needed to match books with BookWyrm.
    """

    id: str = Field(
        ...,
        description="Unique library item ID",
    )
    title: str = Field(
        ...,
        min_length=1,
        description="Book title",
    )
    author: str = Field(
        ...,
        min_length=1,
        description="Primary author name",
    )
    isbn: str | None = Field(
        default=None,
        description="ISBN-10 or ISBN-13",
    )
    asin: str | None = Field(
        default=None,
        description="Amazon ASIN",
    )
    cover_url: str | None = Field(
        default=None,
        description="Cover image URL or path",
    )
    duration: float | None = Field(
        default=None,
        description="Total duration in seconds",
    )
    description: str | None = Field(
        default=None,
        description="Book description/summary",
    )
    subtitle: str | None = Field(
        default=None,
        description="Book subtitle",
    )
    publisher: str | None = Field(
        default=None,
        description="Publisher name",
    )
    published_year: str | None = Field(
        default=None,
        description="Publication year",
    )

    @field_validator("title", "author")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        """Ensure title and author are non-empty strings."""
        if not v or not v.strip():
            raise ValueError("Title and author cannot be empty")
        return v.strip()

    @field_validator("isbn")
    @classmethod
    def validate_isbn(cls, v: str | None) -> str | None:
        """Validate and normalize ISBN format."""
        if not v:
            return None
        # Remove hyphens and spaces
        clean_isbn = v.replace("-", "").replace(" ", "")
        # ISBN-10 or ISBN-13 should be 10 or 13 digits
        if len(clean_isbn) not in (10, 13):
            return None  # Invalid ISBN, return None instead of raising
        return clean_isbn

    def __repr__(self) -> str:
        """String representation for debugging."""
        return (
            f"LibraryMetadata(id={self.id!r}, "
            f"title={self.title!r}, "
            f"author={self.author!r}, "
            f"isbn={self.isbn!r}, "
            f"asin={self.asin!r}, "
            f"duration={self.duration}s, "
            f"cover_url={self.cover_url!r})"
        )

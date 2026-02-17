"""Pydantic schemas for book mapping API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MappingCreate(BaseModel):
    """Request to create manual mapping."""

    abs_library_item_id: str = Field(
        ..., min_length=1, max_length=255, description="Audiobookshelf library item ID"
    )
    bookwyrm_book_id: str = Field(
        ..., min_length=1, max_length=255, description="BookWyrm book ID"
    )
    confidence_score: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Match confidence (0.0-1.0)"
    )
    is_manual: bool = Field(default=True, description="Whether manually created")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "abs_library_item_id": "li_abc123def456",
                "bookwyrm_book_id": "123456",
                "confidence_score": 1.0,
                "is_manual": True,
            }
        }
    )


class MappingUpdate(BaseModel):
    """Request to update mapping."""

    confidence_score: float | None = Field(None, ge=0.0, le=1.0)
    is_manual: bool | None = None

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "confidence_score": 0.95,
                "is_manual": False,
            }
        }
    )


class MappingResponse(BaseModel):
    """Response with mapping details."""

    id: int = Field(gt=0, description="Mapping ID")
    user_id: int = Field(gt=0, description="User ID")
    abs_library_item_id: str = Field(max_length=255, description="ABS library item ID")
    bookwyrm_book_id: str = Field(max_length=255, description="BookWyrm book ID")
    confidence_score: float = Field(ge=0.0, le=1.0, description="Confidence score")
    is_manual: bool = Field(description="Manual mapping flag")
    created_at: datetime = Field(description="Creation timestamp")

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": 1,
                "user_id": 1,
                "abs_library_item_id": "li_abc123def456",
                "bookwyrm_book_id": "123456",
                "confidence_score": 1.0,
                "is_manual": True,
                "created_at": "2026-02-10T12:00:00Z",
            }
        },
    )


class MappingListResponse(BaseModel):
    """Response with list of mappings."""

    mappings: list[MappingResponse]
    total: int

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "mappings": [
                    {
                        "id": 1,
                        "user_id": 1,
                        "abs_library_item_id": "li_abc123def456",
                        "bookwyrm_book_id": "123456",
                        "confidence_score": 1.0,
                        "is_manual": True,
                        "created_at": "2026-02-10T12:00:00Z",
                    }
                ],
                "total": 1,
            }
        }
    )


class UnmatchedBook(BaseModel):
    """Unmatched book from Audiobookshelf."""

    id: str = Field(max_length=255, description="Book ID")
    title: str = Field(max_length=1000, description="Book title")
    author: str = Field(max_length=500, description="Book author")
    isbn: str | None = Field(None, max_length=20, description="ISBN")
    asin: str | None = Field(None, max_length=20, description="ASIN")
    duration: float = Field(ge=0.0, description="Duration in seconds")


class UnmatchedBooksResponse(BaseModel):
    """Response with unmatched books."""

    unmatched_books: list[UnmatchedBook]
    total: int = Field(ge=0, description="Total count")


class BookWyrmSearchRequest(BaseModel):
    """Request to search BookWyrm."""

    title: str = Field(..., min_length=1, max_length=1000, description="Book title")
    author: str | None = Field(None, max_length=500, description="Book author")
    isbn: str | None = Field(None, max_length=20, description="ISBN")


class BookWyrmSearchResult(BaseModel):
    """BookWyrm search result with confidence."""

    id: str = Field(max_length=255, description="Book ID")
    title: str = Field(max_length=1000, description="Book title")
    author: str = Field(max_length=500, description="Book author")
    year: int | None = Field(None, ge=0, le=9999, description="Publication year")
    isbn: str | None = Field(None, max_length=20, description="ISBN")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score")


class BookWyrmSearchResponse(BaseModel):
    """Response with BookWyrm search results."""

    results: list[BookWyrmSearchResult]
    total: int

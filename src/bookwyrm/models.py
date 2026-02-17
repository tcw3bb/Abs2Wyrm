"""
BookWyrm data models.

Pydantic models for BookWyrm books, editions, and search results.
"""

from typing import Optional

from pydantic import BaseModel, Field


class BookWyrmBook(BaseModel):
    """
    BookWyrm book model.

    Represents a book or work in BookWyrm's database.
    """

    id: int = Field(..., description="BookWyrm book ID")
    title: str = Field(..., description="Book title")
    author: str = Field(..., description="Primary author name")
    cover_url: Optional[str] = Field(None, description="Cover image URL")
    isbn: Optional[str] = Field(None, description="ISBN-13 or ISBN-10")
    openlibrary_key: Optional[str] = Field(None, description="OpenLibrary ID (e.g., OL56973184M)")

    def __repr__(self) -> str:
        return (
            f"<BookWyrmBook(id={self.id}, title='{self.title}', "
            f"author='{self.author}')>"
        )


class BookWyrmEdition(BaseModel):
    """
    BookWyrm edition model.

    Represents a specific edition of a book.
    """

    id: int = Field(..., description="BookWyrm edition ID")
    title: str = Field(..., description="Edition title")
    author: str = Field(..., description="Primary author name")
    cover_url: Optional[str] = Field(None, description="Cover image URL")
    isbn: Optional[str] = Field(None, description="ISBN-13 or ISBN-10")
    work_id: Optional[int] = Field(None, description="Parent work ID")
    publisher: Optional[str] = Field(None, description="Publisher name")
    publication_year: Optional[int] = Field(None, description="Year published")

    def __repr__(self) -> str:
        return (
            f"<BookWyrmEdition(id={self.id}, title='{self.title}', "
            f"author='{self.author}', isbn='{self.isbn}')>"
        )


class SearchResult(BaseModel):
    """
    BookWyrm search result model.

    Contains list of books and total result count.
    """

    books: list[BookWyrmBook] = Field(
        default_factory=list, description="List of matching books"
    )
    total_results: int = Field(0, description="Total number of results")

    def __repr__(self) -> str:
        return f"<SearchResult(total={self.total_results}, books={len(self.books)})>"

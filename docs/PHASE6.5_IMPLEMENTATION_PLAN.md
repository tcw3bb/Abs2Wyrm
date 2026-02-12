# Phase 6.5: Manual Mapping API - Implementation Plan

**Status:** PLANNING
**Estimated Time:** 3-4 hours
**Strategy:** Parallel subagents (3 agents working simultaneously)
**Date:** 2026-02-10

---

## Overview

Provide REST API endpoints for users to manually manage book mappings when automatic matching fails or produces incorrect results. This gives users an "escape hatch" for edge cases.

---

## Goals

1. **List unmatched books** - Books in Audiobookshelf with no BookWyrm mapping
2. **Search BookWyrm** - Find potential matches for unmatched books
3. **Create mappings** - Manually link ABS book to BookWyrm book
4. **View mappings** - List all current mappings for a user
5. **Delete mappings** - Remove incorrect mappings
6. **Update mappings** - Modify existing mapping confidence/manual flag

---

## API Endpoints

### 1. GET /api/users/{user_id}/mappings
**Purpose:** List all book mappings for a user
**Response:**
```json
{
  "mappings": [
    {
      "id": 1,
      "abs_library_item_id": "abc123",
      "bookwyrm_book_id": "456",
      "abs_book_title": "Dune",
      "bookwyrm_book_title": "Dune",
      "confidence_score": 0.95,
      "is_manual": false,
      "created_at": "2026-02-10T12:00:00Z"
    }
  ],
  "total": 1
}
```

### 2. GET /api/users/{user_id}/unmatched-books
**Purpose:** List ABS books without BookWyrm mappings
**Logic:** Query ABS library, exclude books with existing mappings
**Response:**
```json
{
  "unmatched_books": [
    {
      "id": "xyz789",
      "title": "The Expanse: Leviathan Wakes",
      "author": "James S.A. Corey",
      "isbn": "9780316129084",
      "duration": 18720.0
    }
  ],
  "total": 1
}
```

### 3. POST /api/users/{user_id}/search-bookwyrm
**Purpose:** Search BookWyrm for potential matches
**Request:**
```json
{
  "title": "Leviathan Wakes",
  "author": "James S.A. Corey",
  "isbn": "9780316129084"
}
```
**Response:**
```json
{
  "results": [
    {
      "id": "12345",
      "title": "Leviathan Wakes (The Expanse, #1)",
      "author": "James S.A. Corey",
      "year": 2011,
      "confidence": 0.98
    }
  ],
  "total": 1
}
```

### 4. POST /api/users/{user_id}/mappings
**Purpose:** Create manual book mapping
**Request:**
```json
{
  "abs_library_item_id": "xyz789",
  "bookwyrm_book_id": "12345",
  "confidence_score": 1.0,
  "is_manual": true
}
```
**Response:** Created mapping object (201 Created)

### 5. DELETE /api/users/{user_id}/mappings/{mapping_id}
**Purpose:** Delete incorrect mapping
**Response:** 204 No Content

### 6. PATCH /api/users/{user_id}/mappings/{mapping_id}
**Purpose:** Update mapping (e.g., mark as verified)
**Request:**
```json
{
  "confidence_score": 1.0,
  "is_manual": true
}
```
**Response:** Updated mapping object

---

## Database Schema (Already Exists)

**BookMapping** model in `src/database/models.py`:
- ✅ `id` - Primary key
- ✅ `user_id` - Foreign key to users
- ✅ `abs_library_item_id` - ABS book ID
- ✅ `bookwyrm_book_id` - BookWyrm book ID
- ✅ `confidence_score` - Match confidence (0.0-1.0)
- ✅ `is_manual` - Whether manually created
- ✅ `created_at` - Timestamp

**No schema changes needed!**

---

## Implementation Strategy - Parallel Subagents

### Subagent 1: Mapping Management API (2-2.5 hours)
**Files to create:**
- `src/api/mappings.py` - FastAPI router with 4 endpoints
- `src/schemas/mappings.py` - Pydantic request/response models
- `tests/unit/test_mappings_api.py` - 25+ tests

**Endpoints:**
1. GET /api/users/{user_id}/mappings - List mappings
2. POST /api/users/{user_id}/mappings - Create mapping
3. PATCH /api/users/{user_id}/mappings/{mapping_id} - Update mapping
4. DELETE /api/users/{user_id}/mappings/{mapping_id} - Delete mapping

**Responsibilities:**
- CRUD operations on BookMapping model
- Input validation (Pydantic schemas)
- User isolation (ensure user_id matches)
- Error handling (404, 400, etc.)
- Unit tests with mocked database

### Subagent 2: Unmatched Books & Search (2-2.5 hours)
**Files to create:**
- `src/services/unmatched_books.py` - Service to find unmatched books
- `src/services/bookwyrm_search.py` - Enhanced search with confidence scoring
- `tests/unit/test_unmatched_books.py` - 15+ tests
- `tests/unit/test_bookwyrm_search.py` - 15+ tests

**Logic:**
1. **Get Unmatched Books:**
   - Query ABS for all books in user's library
   - Query database for existing mappings
   - Return books without mappings

2. **Search BookWyrm:**
   - Use existing BookWyrmClient.search_books()
   - Apply confidence scoring from matching/confidence.py
   - Return ranked results

**Responsibilities:**
- Integrate with ABS client (get library)
- Integrate with BookWyrm client (search)
- Use existing confidence scoring logic
- Handle pagination
- Unit tests with mocked clients

### Subagent 3: Integration & API Registration (0.5-1 hour)
**Files to modify:**
- `src/api/__init__.py` - Export mappings router
- `src/main.py` - Register mappings routes
- `tests/integration/test_manual_mapping.py` - End-to-end tests

**Responsibilities:**
- Wire up all endpoints to FastAPI app
- Add endpoints to main router at `/api/users/{user_id}/...`
- Write integration tests (full flow: unmatched → search → create mapping)
- Ensure all components work together
- Run full test suite

---

## Pydantic Schemas (for Subagent 1)

```python
# src/schemas/mappings.py

from datetime import datetime
from pydantic import BaseModel, Field

class MappingCreate(BaseModel):
    """Request to create manual mapping."""
    abs_library_item_id: str = Field(..., min_length=1)
    bookwyrm_book_id: str = Field(..., min_length=1)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)
    is_manual: bool = Field(default=True)

class MappingUpdate(BaseModel):
    """Request to update mapping."""
    confidence_score: float | None = Field(None, ge=0.0, le=1.0)
    is_manual: bool | None = None

class MappingResponse(BaseModel):
    """Response with mapping details."""
    id: int
    user_id: int
    abs_library_item_id: str
    bookwyrm_book_id: str
    confidence_score: float
    is_manual: bool
    created_at: datetime

    class Config:
        from_attributes = True

class MappingListResponse(BaseModel):
    """Response with list of mappings."""
    mappings: list[MappingResponse]
    total: int

class UnmatchedBook(BaseModel):
    """Unmatched book from Audiobookshelf."""
    id: str
    title: str
    author: str
    isbn: str | None = None
    asin: str | None = None
    duration: float

class UnmatchedBooksResponse(BaseModel):
    """Response with unmatched books."""
    unmatched_books: list[UnmatchedBook]
    total: int

class BookWyrmSearchRequest(BaseModel):
    """Request to search BookWyrm."""
    title: str = Field(..., min_length=1)
    author: str | None = None
    isbn: str | None = None

class BookWyrmSearchResult(BaseModel):
    """BookWyrm search result with confidence."""
    id: str
    title: str
    author: str
    year: int | None = None
    isbn: str | None = None
    confidence: float

class BookWyrmSearchResponse(BaseModel):
    """Response with BookWyrm search results."""
    results: list[BookWyrmSearchResult]
    total: int
```

---

## Service Layer Logic (for Subagent 2)

### UnmatchedBooksService

```python
# src/services/unmatched_books.py

class UnmatchedBooksService:
    """Service to find books without BookWyrm mappings."""

    def __init__(self, abs_client: AudiobookshelfClient, db_session: AsyncSession):
        self.abs_client = abs_client
        self.db_session = db_session

    async def get_unmatched_books(self, user_id: int) -> list[UnmatchedBook]:
        """
        Get ABS books without BookWyrm mappings.

        Steps:
        1. Get all books from ABS library
        2. Query existing mappings from database
        3. Filter out books that have mappings
        4. Return unmatched books
        """
        # Get ABS library (need to implement get_library method in ABS client)
        abs_books = await self.abs_client.get_all_library_items()

        # Get existing mappings
        stmt = select(BookMapping.abs_library_item_id).where(
            BookMapping.user_id == user_id
        )
        result = await self.db_session.execute(stmt)
        mapped_ids = {row[0] for row in result.fetchall()}

        # Filter unmatched
        unmatched = [
            book for book in abs_books
            if book["id"] not in mapped_ids
        ]

        return unmatched
```

### BookWyrmSearchService

```python
# src/services/bookwyrm_search.py

class BookWyrmSearchService:
    """Enhanced BookWyrm search with confidence scoring."""

    def __init__(self, bookwyrm_client: BookWyrmClient):
        self.bookwyrm_client = bookwyrm_client
        self.confidence_scorer = ConfidenceScorer()  # From matching module

    async def search_with_confidence(
        self, title: str, author: str | None = None, isbn: str | None = None
    ) -> list[BookWyrmSearchResult]:
        """
        Search BookWyrm and score results by confidence.

        Steps:
        1. Search BookWyrm by title (and author/ISBN if provided)
        2. For each result, calculate confidence score
        3. Sort by confidence descending
        4. Return top 10 results
        """
        # Search BookWyrm
        results = await self.bookwyrm_client.search_books(
            title=title, author=author
        )

        # Score each result
        scored_results = []
        for result in results:
            confidence = self.confidence_scorer.calculate_confidence(
                abs_book={"title": title, "author": author, "isbn": isbn},
                bookwyrm_book=result
            )
            scored_results.append({
                **result,
                "confidence": confidence
            })

        # Sort by confidence descending
        scored_results.sort(key=lambda x: x["confidence"], reverse=True)

        return scored_results[:10]  # Top 10
```

---

## Testing Strategy

### Unit Tests (Subagents 1 & 2)

**Mappings API Tests (25 tests):**
- Create mapping: valid input, duplicate check, user isolation
- List mappings: empty list, multiple mappings, pagination
- Update mapping: valid update, partial update, 404 handling
- Delete mapping: successful delete, 404 handling, cascade check
- Error cases: invalid user_id, malformed requests

**Unmatched Books Tests (15 tests):**
- Get unmatched: no mappings, some mappings, all mapped
- Empty library handling
- ABS client error handling

**BookWyrm Search Tests (15 tests):**
- Search with title only
- Search with title + author
- Search with ISBN
- Confidence scoring accuracy
- Empty results handling
- BookWyrm client error handling

### Integration Tests (Subagent 3)

**End-to-end flow test:**
1. Create user with ABS credentials
2. Get unmatched books (should have some)
3. Search BookWyrm for one unmatched book
4. Create manual mapping
5. Verify mapping appears in list
6. Verify book no longer in unmatched list
7. Delete mapping
8. Verify book back in unmatched list

---

## API Router Structure

```python
# src/api/mappings.py

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/users/{user_id}/mappings", tags=["mappings"])

@router.get("", response_model=MappingListResponse)
async def list_mappings(
    user_id: int,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """List all book mappings for a user."""
    pass

@router.post("", response_model=MappingResponse, status_code=status.HTTP_201_CREATED)
async def create_mapping(
    user_id: int,
    mapping: MappingCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create manual book mapping."""
    pass

@router.patch("/{mapping_id}", response_model=MappingResponse)
async def update_mapping(
    user_id: int,
    mapping_id: int,
    mapping: MappingUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update existing mapping."""
    pass

@router.delete("/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mapping(
    user_id: int,
    mapping_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Delete mapping."""
    pass

# Separate router for unmatched/search
router_utils = APIRouter(prefix="/users/{user_id}", tags=["book-matching"])

@router_utils.get("/unmatched-books", response_model=UnmatchedBooksResponse)
async def get_unmatched_books(
    user_id: int,
    abs_client: AudiobookshelfClient = Depends(get_abs_client),
    db: AsyncSession = Depends(get_db)
):
    """Get ABS books without BookWyrm mappings."""
    pass

@router_utils.post("/search-bookwyrm", response_model=BookWyrmSearchResponse)
async def search_bookwyrm(
    user_id: int,
    search: BookWyrmSearchRequest,
    bookwyrm_client: BookWyrmClient = Depends(get_bookwyrm_client)
):
    """Search BookWyrm for potential matches."""
    pass
```

---

## Dependencies Needed

### New Methods in Existing Clients

**AudiobookshelfClient** (`src/audiobookshelf/client.py`):
- Add `get_all_library_items()` method to fetch user's full library
- Returns list of book metadata dicts

**No changes needed for BookWyrmClient** - already has `search_books()`

---

## Task Breakdown

### Pre-Work (10 minutes)
- [ ] Create branch: `feature/phase-6.5-manual-mapping-api`
- [ ] Review existing BookMapping model
- [ ] Review existing confidence scoring logic

### Subagent 1: Mapping Management API (2-2.5 hours)
- [ ] Create `src/schemas/mappings.py` with Pydantic models
- [ ] Create `src/api/mappings.py` with 4 CRUD endpoints
- [ ] Write `tests/unit/test_mappings_api.py` (25+ tests)
- [ ] Test locally, ensure all pass

### Subagent 2: Unmatched Books & Search (2-2.5 hours)
- [ ] Add `get_all_library_items()` to AudiobookshelfClient
- [ ] Create `src/services/unmatched_books.py`
- [ ] Create `src/services/bookwyrm_search.py`
- [ ] Create API endpoints for unmatched/search
- [ ] Write tests (30+ tests total)

### Subagent 3: Integration (0.5-1 hour)
- [ ] Wire up routers to `src/main.py`
- [ ] Export from `src/api/__init__.py`
- [ ] Write `tests/integration/test_manual_mapping.py` (5-10 tests)
- [ ] Run full test suite
- [ ] Fix any integration issues

### Post-Work (15 minutes)
- [ ] Run full test suite (ensure 100% existing tests still pass)
- [ ] Run linter (black, flake8)
- [ ] Update `MASTER_TODO.md`
- [ ] Create `PHASE6.5_COMPLETION_SUMMARY.md`

---

## Success Criteria

- ✅ All 6 API endpoints working
- ✅ 60+ new tests passing
- ✅ Existing tests still pass (451/456 minimum)
- ✅ Integration test demonstrates full flow
- ✅ Code formatted (black) and linted (flake8)
- ✅ Documentation complete

---

## Estimated Timeline

| Task | Time | Agent |
|------|------|-------|
| Pre-work | 10 min | Main |
| Subagent 1 | 2-2.5 hours | Task tool (mapping API) |
| Subagent 2 | 2-2.5 hours | Task tool (unmatched/search) |
| Subagent 3 | 0.5-1 hour | Task tool (integration) |
| Post-work | 15 min | Main |
| **Total** | **3-4 hours** | **Parallel execution** |

**Note:** Subagents 1 and 2 run in parallel, reducing total wall time to ~2.5-3 hours.

---

## Risks & Mitigations

**Risk 1:** ABS client might not have library listing method
**Mitigation:** Check ABS API docs, implement if needed (30 min)

**Risk 2:** Confidence scoring might need tuning for manual search
**Mitigation:** Use existing logic, adjust thresholds if needed

**Risk 3:** Subagent conflicts (editing same files)
**Mitigation:** Clear file ownership boundaries (see task breakdown)

---

## Future Enhancements (Out of Scope)

- [ ] Web UI for manual mapping (separate phase)
- [ ] Bulk mapping operations
- [ ] Import/export mappings (CSV)
- [ ] Mapping history/audit log
- [ ] Suggested corrections based on community data

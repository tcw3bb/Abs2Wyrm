# /home/twebb/code/Abs2Wyrm/src/services/ - Codemap

## Responsibility

This folder contains the service layer for business logic, providing orchestration between external APIs (Audiobookshelf, BookWyrm) and the database. It handles three main workflows:

1. **Book Create Requests** - Approval workflow for creating books in BookWyrm with secure token-based approve/reject actions
2. **Unmatched Books** - Discovery of Audiobookshelf books that lack BookWyrm mappings
3. **BookWyrm Search** - Enhanced search with confidence scoring for book matching

## Design

### Key Patterns

- **Service Classes**: Each service encapsulates a single workflow (`BookCreateRequestService`, `UnmatchedBooksService`, `BookWyrmSearchService`)
- **Async/Await**: All database and external API calls are asynchronous using SQLAlchemy async and aiohttp clients
- **Token-based Approval**: Uses cryptographically secure tokens (HMAC) with expiration for approval/rejection actions
- **Idempotency**: Book create requests use SHA256-based idempotency keys to prevent duplicate requests
- **Confidence Scoring**: Fuzzy matching with weighted scoring (60% title, 40% author) for search result ranking

### Abstractions

- `BookCreateRequestService`: Manages request lifecycle (pending -> approved/rejected -> executing -> executed/failed)
- `UnmatchedBooksService`: Filters mapped books from ABS library items
- `BookWyrmSearchService`: Wraps BookWyrm client with confidence scoring logic

## Flow

### Book Create Request Flow

1. User initiates a book create request with payload
2. Service creates pending request (or reuses existing active one)
3. Generates approve/reject tokens with 15-minute TTL
4. User clicks approve/reject link with token
5. Service verifies token, checks expiration, updates status
6. Background job executes approved requests, marks as executed/failed

### Unmatched Books Flow

1. Fetch all library items from Audiobookshelf
2. Query existing BookMapping records for user
3. Filter out already-mapped books
4. Return unmatched books with metadata (title, author, ISBN, ASIN, duration)

### BookWyrm Search Flow

1. If ISBN provided, try direct lookup first (highest confidence: 0.99)
2. Otherwise, perform text search on BookWyrm
3. Calculate confidence for each result using fuzzy matching
4. Sort by confidence descending, return top 10

## Integration

### Dependencies

- **Database**: Uses SQLAlchemy 2.0 async with `BookCreateRequest` and `BookMapping` models
- **External APIs**: `AudiobookshelfClient` and `BookWyrmClient` from `src.audiobookshelf` and `src.bookwyrm`
- **Utilities**:
  - `approval_tokens` module for token generation/verification
  - `src.matching` for fuzzy matching (title, author) and ISBN normalization

### Consumed By

- API routes (FastAPI endpoints) for user-facing actions
- Background tasks/jobs for executing approved requests and expiring stale requests

### Data Models

- `BookCreateRequest`: Stores request state, tokens, payload, status transitions
- `BookMapping`: Tracks ABS-to-BookWyrm mappings (used for filtering unmatched)

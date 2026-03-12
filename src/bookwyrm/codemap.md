# BookWyrm Module Codemap

## Responsibility

This module provides a Python client for interacting with BookWyrm social reading platform instances. It handles:

- **Authentication**: Session-based login with Django form authentication and CSRF token management
- **Bot Protection Bypass**: Implements Anubis proof-of-work challenge solver (HTTP-based and Playwright browser fallback)
- **Book Operations**: Search by title/ISBN/OpenLibrary ID, create new books via multi-step form flow
- **Shelf Management**: Add books to reading shelf, mark books as finished
- **Progress Tracking**: Update reading progress percentage via readthrough API
- **Session Persistence**: Supports both in-memory and database-backed encrypted session storage

## Design

### Architecture Pattern: Mixin-based Composition

The client uses Python mixins to compose functionality:

```
BookWyrmClient
├── SearchMixin     - Book search by title, ISBN, OpenLibrary ID
├── ShelfMixin     - Add to shelf, mark finished
├── ProgressMixin  - Update reading progress
└── BookCreatorMixin - Create books via form flow
```

### Key Design Decisions

1. **Session Management**: `BookWyrmSession` handles all auth with two modes:
   - In-memory: Credentials passed directly, session encrypted for temp storage
   - Database-backed: Encrypted session loaded/saved to User record

2. **CSRF Handling**: Extracts tokens from both cookies (preferred) and HTML forms as fallback

3. **Anubis Bypass Strategy**: Two-tier approach:
   - Primary: HTTP-based SHA256 proof-of-work solver (faster, no browser)
   - Fallback: Playwright browser automation (slower, more reliable)

4. **Rate Limiting**: Integrates with `RateLimiter` (30 requests/minute configurable)

5. **Book Creation Flow**: Two-step POST process - initial submission returns confirm page, then confirm POST creates the book

### Data Models

- `BookWyrmBook`: Core book entity (id, title, author, cover_url, isbn, openlibrary_key)
- `BookWyrmEdition`: Specific edition with publisher, publication year
- `SearchResult`: Paginated search results container

## Flow

### Authentication Flow

```
1. BookWyrmSession.login()
2. AnubisSession.solve_and_authenticate() - Solve bot challenge if present
3. GET /login - Fetch login page, extract CSRF token
4. POST /login/ - Submit credentials with CSRF token
5. Store session cookie - For subsequent requests
6. (DB mode) Encrypt and save session to User.bookwyrm_session
```

### Book Search Flow

```
1. Client.search_book(title) / get_book_by_isbn() / get_book_by_openlibrary_id()
2. Acquire rate limit token
3. Ensure session valid (refresh_if_needed)
4. GET /search.json?q=... or /isbn/{isbn}.json or /book/{olid}.json
5. Parse JSON response via parsers.py
6. Return BookWyrmBook objects
```

### Book Creation Flow

```
1. Client.create_book_from_metadata(title, author, ...)
2. GET /create-book/ - Fetch fresh CSRF token
3. POST /create-book/ - Submit metadata (may return confirm page)
4. Parse confirm form if returned
5. POST to confirm URL - Complete creation
6. Extract book ID from redirect location or response
7. Fallback: Search for created book if ID not in response
```

## Integration

### External Dependencies

- **aiohttp**: Async HTTP client for all requests
- **BeautifulSoup** (lxml): HTML parsing for CSRF extraction and form handling
- **Pydantic**: Data validation models
- **SQLAlchemy**: Database session integration
- **Playwright**: Browser automation fallback (optional)

### Connected Modules

| Module | Connection |
|--------|------------|
| `src.database.models` | User model for credential/session storage |
| `src.database.encryption` | Fernet encryption for passwords and sessions |
| `src.utils.rate_limiter` | Token bucket rate limiting |
| `src.utils.retry` | Exponential backoff retry decorator |
| `src.utils.ssrf_protection` | URL validation for Playwright navigation |
| `src.constants` | Rate limit configuration values |

### API Interaction Pattern

All operations follow this pattern:

1. Call `session.refresh_if_needed()` to ensure valid auth
2. Call `rate_limiter.acquire()` to respect rate limits
3. Make HTTP request with CSRF token in form data and Referer header
4. Handle response errors (401 = session expired, 429 = rate limited)
5. Parse JSON/HTML response
6. Return typed results or raise specific exceptions

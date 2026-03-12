# codemap.md - Clients Module

## Responsibility

This module provides unified client interfaces for two external services:
- **Audiobookshelf**: Real-time progress tracking via WebSocket and REST API for library operations
- **BookWyrm**: Book search, shelf management, and reading progress synchronization

The module acts as a re-export layer, exposing `AudiobookshelfClient` and `BookWyrmClient` classes for use throughout the application.

## Design

### Factory Pattern (`from_user`)
Both clients use a factory method to instantiate from database `User` models:
```python
abs_client = AudiobookshelfClient.from_user(user, settings.abs_url)
bookwyrm_client = BookWyrmClient.from_user(user, settings.bookwyrm_domain)
```
This handles credential decryption and validation automatically.

### Audiobookshelf Architecture
- **WebSocket**: Socket.IO connection for real-time `progress_update` events
- **REST API**: Library metadata, cover images, item matching via `LibraryAPI`
- **Authentication**: JWT token via username/password or API key
- **Reconnection**: Exponential backoff (1-16s delay, up to 10 attempts)

### BookWyrm Architecture
- **Session-based auth**: Django form-based login with CSRF tokens
- **Mixins**: `SearchMixin`, `ShelfMixin`, `ProgressMixin`, `BookCreatorMixin`
- **Rate limiting**: Token bucket (30 requests/minute)
- **Anubis bypass**: HTTP solver + Playwright fallback for DDoS protection
- **Session persistence**: In-memory or database-backed (encrypted cookies)

## Flow

### Audiobookshelf Flow
1. `from_user()` decrypts credentials from User model
2. `connect()` performs JWT login and establishes WebSocket connection
3. WebSocket receives `user_media_progress_updated` events
4. Registered callbacks receive `ProgressUpdate` objects
5. `LibraryAPI` provides REST operations for metadata/covers

### BookWyrm Flow
1. `from_user()` creates `BookWyrmSession` with credentials
2. Session performs login (handles Anubis challenge if present)
3. CSRF token extracted from login response cookies
4. Subsequent requests include CSRF token in form data
5. Session auto-refreshes on 401 responses

## Integration

### Used By
- **Sync Worker** (`src/worker/sync_worker.py`): Creates both clients per user for progress synchronization
- **CLI Commands** (`src/cli/commands/import_all_books.py`): Batch import workflow
- **API Endpoints** (`src/api/book_create.py`, `src/api/book_utils.py`): On-demand book operations

### Dependencies
- **Database**: `User` model for credential storage
- **Encryption**: `decrypt_password()` for credential retrieval
- **Config**: `settings.abs_url`, `settings.bookwyrm_domain`

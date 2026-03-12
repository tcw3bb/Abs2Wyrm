# Audiobookshelf Module Codemap

## Responsibility

This module provides a client for connecting to Audiobookshelf (ABS) servers - a self-hosted audiobook platform. Its primary job is to:

- **Real-time progress tracking**: Monitor audiobook listening progress via WebSocket events and REST polling
- **Library operations**: Fetch metadata, cover images, and perform library item management via REST API
- **Authentication**: Handle login with username/password or API key authentication

## Design

### Key Patterns

1. **Dual Communication Channels**:
   - WebSocket (Socket.IO) for real-time progress updates
   - REST API for metadata retrieval and library operations

2. **Composite Client Architecture**:
   - `AudiobookshelfClient` - Main facade combining WebSocket + REST
   - `WebSocketManager` - Handles Socket.IO connection and events
   - `LibraryAPI` - Handles REST API calls

3. **Callback-based Event System**:
   - Callbacks registered for progress updates (sync or async)
   - `invoke_callbacks()` utility handles both callback types

4. **Polling Fallback**:
   - `ProgressPoller` polls REST API since ABS doesn't broadcast progress via WebSocket for API key authentication
   - Filters to relevant books (all in-progress + last 5 finished)

5. **Reconnection with Exponential Backoff**:
   - WebSocket manager handles automatic reconnection
   - Configurable max attempts and backoff parameters

### Data Models

- `ProgressUpdate` - Pydantic model for progress events (library_item_id, progress, current_time, duration, is_finished)
- `LibraryMetadata` - Pydantic model for book metadata (title, author, isbn, asin, cover_url, duration)

## Flow

### Connection Flow
1. Create `AudiobookshelfClient` with URL + credentials
2. Call `connect()` which:
   - Authenticates via `login()` to get JWT token
   - Connects WebSocket with token via `WebSocketManager`
3. Register callbacks via `on_progress_update()`
4. Client receives real-time progress events from WebSocket

### Progress Detection Flow
1. **WebSocket Path**: `_on_progress_update()` receives events -> validates -> invokes callbacks
2. **Polling Path**: `ProgressPoller._poll_loop()` polls `/api/me` -> filters relevant books -> compares with last known progress -> invokes callbacks on significant changes

### Library Operations Flow
1. Client delegates to `LibraryAPI`
2. `LibraryAPI` gets token, makes authenticated requests
3. Returns parsed/validated data via Pydantic models

## Integration

### Upstream (Depends On)
- `src.database.models.User` - For creating client from stored user credentials
- `src.database.encryption` - For decrypting stored passwords/API keys
- `aiohttp` - HTTP client for REST API
- `python-socketio` - WebSocket communication

### Downstream (Uses This)
- **Sync service** - Uses `AudiobookshelfClient` to track user progress
- Progress updates trigger BookWyrm synchronization

### External API
- Audiobookshelf server at configurable URL
- Endpoints used:
  - `POST /login` - Authentication
  - `GET /api/me` - User progress
  - `GET /api/items/{id}` - Library item metadata
  - `GET /api/items/{id}/cover` - Cover image
  - `POST /api/items/{id}/match` - Quick Match (metadata provider)
  - `POST /api/items/{id}/scan` - Rescan library item
  - WebSocket at root URL for real-time events

# Worker Module Codemap

## Responsibility

Background worker module for syncing audiobook progress from Audiobookshelf to BookWyrm. Manages WebSocket connections for all active users, listens for playback progress updates, and synchronizes listening progress to BookWyrm. Also handles failed sync operations with a dead letter queue for retry.

## Design

- **SyncWorker**: Central orchestrator that manages connections for all active users. Uses asyncio for concurrent handling. Maintains dictionaries of connections, pollers, and pause detectors per user.
- **EventRouter**: Validates incoming WebSocket events using Pydantic schemas and routes them to the ProgressSyncer. Provides event enrichment with book metadata.
- **DeadLetterQueue**: Persistence layer for failed sync operations. Stores FailedSync records in database with retry tracking.
- **Async patterns**: All I/O operations are async. Uses `AudiobookshelfClient` for WebSocket/REST and `BookWyrmClient` for BookWyrm API.
- **Dependency injection**: Accepts `db_session_factory` callable in constructor for database sessions.

## Flow

1. **Startup**: `SyncWorker.start()` queries all active users from database
2. **Connection**: For each user, creates `AudiobookshelfClient` (WebSocket) and `ProgressPoller` (REST polling)
3. **Event detection**: Progress updates arrive via:
   - WebSocket events (real-time)
   - REST API polling (periodic, primary mechanism)
4. **Event handling**: `_handle_progress_event()` is triggered for each update
5. **Sync execution**:
   - Fetches book metadata from Audiobookshelf
   - Creates sync components (`BookWyrmClient`, `BookMatcher`, `PauseDetector`)
   - Executes sync via `ProgressSyncer.sync_progress()`
6. **Error handling**: Failed syncs are recorded to `DeadLetterQueue` for later retry

## Integration

- **Audiobookshelf**: WebSocket + REST API for library items and progress data
- **BookWyrm**: REST API for updating reading progress
- **Database**: Reads `User` records, stores `FailedSync` records in dead letter queue
- **Internal modules**:
  - `src.matching.BookMatcher` - matches books between systems
  - `src.sync.ProgressSyncer` - executes the sync logic
  - `src.sync.PauseDetector` - detects pauses to avoid false syncs
  - `src.audiobookshelf.ProgressPoller` - polls REST API for progress

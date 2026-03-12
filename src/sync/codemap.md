# Sync Module Codemap

## Responsibility

The sync module is the core engine of Abs2Wyrm, responsible for synchronizing audiobook listening progress from Audiobookshelf to BookWyrm. It bridges the two systems by:

- Detecting when to sync (pause detection)
- Matching Audiobookshelf books to BookWyrm books (mapping)
- Converting time-based progress to percentage-based progress
- Updating BookWyrm with reading progress and finish status
- Tracking sync state and preventing duplicates

## Design

### Key Components

| Component | Purpose |
|-----------|---------|
| `ProgressSyncer` | Main orchestrator - coordinates the entire sync flow |
| `MappingManager` | Manages book mappings between ABS and BookWyrm |
| `PauseDetector` | Determines optimal sync timing using multiple strategies |
| `BookWyrmSyncer` | Handles BookWyrm API calls with fault tolerance |
| `SyncStateManager` | Tracks sync state and detects duplicate syncs |
| `ProgressConverter` | Converts time (seconds) to percentage (0.0-1.0) |

### Patterns

- **Circuit Breaker**: Per-user circuit breakers protect against failing BookWyrm API calls
- **Dead Letter Queue**: Failed syncs are queued for retry
- **Idempotency**: Duplicate detection prevents redundant syncs
- **Confidence Thresholds**: Book matching uses configurable confidence scores for auto-add vs manual review

### Sync Triggers (PauseDetector)

1. **First update**: Always syncs the first update for a user/book pair
2. **Finished**: Always syncs when audiobook is marked complete
3. **Inactivity**: Triggers after N seconds without progress updates (default: 120s)
4. **Progress delta**: Triggers when progress changes by N% (default: 5%)
5. **Minimum interval**: Prevents syncing more frequently than N seconds (default: 60s)

## Flow

```
Audiobookshelf WebSocket Event
              │
              ▼
    ┌─────────────────┐
    │ProgressConverter│
    │ time → percentage│
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │  PauseDetector  │
    │ should_sync()?  │
    └────────┬────────┘
             │ if yes
             ▼
    ┌─────────────────┐
    │ MappingManager  │
    │ get/create map  │
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │SyncStateManager│
    │ is_duplicate()? │
    └────────┬────────┘
             │ if not duplicate
             ▼
    ┌─────────────────┐
    │ BookWyrmSyncer  │
    │ update_progress │
    │ mark_finished   │
    └────────┬────────┘
             │
             ▼
    ┌─────────────────┐
    │SyncStateManager│
    │update_sync_state│
    └─────────────────┘
```

## Integration

### Inputs
- **Audiobookshelf WebSocket**: Receives progress updates via Socket.IO events
- **BookMatcher**: Used by MappingManager to find matching BookWyrm books

### Outputs
- **BookWyrm API**: Updates reading progress and finish status via BookWyrmClient
- **Database**: Stores book mappings (BookMapping) and sync state (SyncState)

### Dependencies
- `src.audiobookshelf.client`: ABS API client
- `src.bookwyrm.client`: BookWyrm API client
- `src.matching`: BookMatcher service
- `src.database.models`: SyncState, BookMapping models
- `src.monitoring.metrics`: MetricsInstrumentor for sync tracking
- `src.utils.circuit_breaker`: CircuitBreaker for fault tolerance
- `src.worker.dead_letter_queue`: DLQ for failed syncs

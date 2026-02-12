# Integration Phase Implementation Plan

**Goal:** Wire all components together for end-to-end Audiobookshelf → BookWyrm sync

**Estimated Time:** 6-8 hours (wall time with 4 parallel subagents: ~2 hours)

**Status:** 📋 PLANNING

---

## Overview

Connect the following existing components into a working system:
1. **Audiobookshelf WebSocket** → Real-time progress events
2. **ProgressSyncer** → Orchestration layer (existing)
3. **BookMatcher** → Book matching service (existing)
4. **BookWyrm API** → Progress updates (existing)
5. **Manual Mapping API** → User overrides (existing)

**What's Missing:** Background worker to tie everything together + error handling + monitoring

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Background Worker                         │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ WebSocket Event Listener (Audiobookshelf)                  │ │
│  │ - Connects to ABS Socket.IO                                │ │
│  │ - Authenticates with user tokens                           │ │
│  │ - Listens for "user_media_progress_updated" events         │ │
│  └─────────────────────┬──────────────────────────────────────┘ │
│                        │                                          │
│                        ▼                                          │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ Event Router                                               │ │
│  │ - Validates event data                                     │ │
│  │ - Enriches with user context                              │ │
│  │ - Routes to ProgressSyncer                                │ │
│  └─────────────────────┬──────────────────────────────────────┘ │
│                        │                                          │
│                        ▼                                          │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │ ProgressSyncer (Existing)                                  │ │
│  │ - Convert time → percentage                                │ │
│  │ - Pause detection                                          │ │
│  │ - Book matching/mapping                                    │ │
│  │ - Sync to BookWyrm                                         │ │
│  └─────────────────────┬──────────────────────────────────────┘ │
│                        │                                          │
│  ┌─────────────────────┴──────────────────┐                     │
│  │                                         │                     │
│  ▼                                         ▼                     │
│ BookWyrm API                      Error Recovery                │
│ - Update progress                 - Retry with backoff          │
│ - Mark finished                   - Dead letter queue           │
│                                    - Circuit breaker            │
└─────────────────────────────────────────────────────────────────┘
         │                                    │
         ▼                                    ▼
   ┌──────────┐                        ┌──────────┐
   │ BookWyrm │                        │ Database │
   │  Server  │                        │ (SQLite) │
   └──────────┘                        └──────────┘
```

---

## Parallel Implementation Strategy

### Subagent 1: Background Worker & Event Handling
**Estimated:** 2-3 hours
**Files to Create:**
- `src/worker/__init__.py`
- `src/worker/sync_worker.py` (WebSocket event listener)
- `src/worker/event_router.py` (Event validation and routing)

**Files to Modify:**
- `src/main.py` (Add worker startup)

**Tests:**
- `tests/unit/test_sync_worker.py` (WebSocket connection, event handling)
- `tests/unit/test_event_router.py` (Event validation, routing logic)

**AI Agent Prompt:**
```
Create a background worker service that:
1. Connects to Audiobookshelf WebSocket (Socket.IO) for each user in database
2. Listens for "user_media_progress_updated" events
3. Validates event data (schema validation with Pydantic)
4. Routes valid events to ProgressSyncer
5. Handles WebSocket disconnections with auto-reconnect
6. Supports graceful shutdown (closes all connections cleanly)

Requirements:
- Use python-socketio library (already in requirements.txt)
- Authenticate each connection with user's ABS token (decrypt from database)
- Log all events (DEBUG: raw event, INFO: processed event, ERROR: failures)
- Use asyncio.create_task() for concurrent event processing
- Follow existing patterns in src/audiobookshelf/client.py for auth
- Write comprehensive unit tests with mocked WebSocket connections
```

**Key Implementation Details:**
- Each user gets their own WebSocket connection
- Worker runs in separate asyncio task (non-blocking)
- Events are processed asynchronously (don't block WebSocket listener)
- Connection pool management (max connections per worker)

---

### Subagent 2: Error Recovery & Retry Logic
**Estimated:** 2 hours
**Files to Create:**
- `src/utils/retry.py` (Retry decorator with exponential backoff)
- `src/utils/circuit_breaker.py` (Circuit breaker pattern)
- `src/worker/dead_letter_queue.py` (Failed sync tracking)

**Files to Modify:**
- `src/sync/progress_syncer.py` (Wrap BookWyrm calls with retry logic)

**Tests:**
- `tests/unit/test_retry.py` (Retry logic, backoff calculation)
- `tests/unit/test_circuit_breaker.py` (Circuit states, threshold)
- `tests/unit/test_dead_letter_queue.py` (Failed sync persistence)

**AI Agent Prompt:**
```
Implement robust error recovery for sync operations:

1. **Retry Decorator** (src/utils/retry.py):
   - Exponential backoff (base_delay * 2^attempt)
   - Max attempts configurable (default 3)
   - Retry on specific exceptions (network errors, 5xx responses)
   - Don't retry on client errors (4xx)
   - Log each retry attempt with context

2. **Circuit Breaker** (src/utils/circuit_breaker.py):
   - States: CLOSED (normal), OPEN (failing), HALF_OPEN (testing recovery)
   - Failure threshold: 5 failures → OPEN (configurable)
   - Reset timeout: 60 seconds (configurable)
   - Metric tracking: success/failure counts, state changes

3. **Dead Letter Queue** (src/worker/dead_letter_queue.py):
   - Persist failed syncs to database (new table: failed_syncs)
   - Track: user_id, abs_book_id, error_message, retry_count, last_attempt
   - API endpoint: GET /api/admin/failed-syncs (for monitoring)
   - Retry mechanism: Background task to retry failed syncs every 5 minutes

4. **Integration with ProgressSyncer**:
   - Wrap self.bookwyrm_client.update_progress() with retry decorator
   - Wrap self.bookwyrm_client.mark_finished() with retry decorator
   - Add circuit breaker around BookWyrm API calls
   - Send to dead letter queue after max retries exhausted

Requirements:
- Use existing database session for failed_syncs table
- Follow SQLAlchemy patterns from src/database/models.py
- Write comprehensive unit tests (mock all external calls)
- Test circuit breaker state transitions
```

**Key Implementation Details:**
- Retry decorator should be reusable (not just for sync)
- Circuit breaker per user (not global) to isolate failures
- Dead letter queue supports manual retry via API

---

### Subagent 3: Monitoring & Health Checks
**Estimated:** 1.5 hours
**Files to Create:**
- `src/monitoring/__init__.py`
- `src/monitoring/metrics.py` (Prometheus metrics)
- `src/monitoring/health.py` (Health check logic)
- `src/api/health.py` (Health check endpoints)

**Files to Modify:**
- `src/main.py` (Register health endpoints, start metrics server)

**Tests:**
- `tests/unit/test_health.py` (Health check logic)
- `tests/integration/test_health_endpoint.py` (API endpoint)

**AI Agent Prompt:**
```
Add production-ready monitoring and health checks:

1. **Prometheus Metrics** (src/monitoring/metrics.py):
   - Counter: sync_attempts_total (labels: user_id, status=success|failure)
   - Counter: websocket_events_total (labels: user_id, event_type)
   - Histogram: sync_duration_seconds (labels: user_id)
   - Gauge: active_websocket_connections
   - Gauge: circuit_breaker_state (labels: user_id, state=closed|open|half_open)
   - Use prometheus_client library (add to requirements-dev.txt if needed)

2. **Health Check Logic** (src/monitoring/health.py):
   - Database connectivity check (SELECT 1)
   - WebSocket connection check (count active connections)
   - BookWyrm API reachability (HEAD request with timeout)
   - Audiobookshelf API reachability (HEAD request with timeout)
   - Return: { "status": "healthy|degraded|unhealthy", "checks": {...} }

3. **Health Endpoints** (src/api/health.py):
   - GET /health → Minimal check (200 if service running)
   - GET /health/ready → Full readiness check (200 if all dependencies healthy)
   - GET /health/live → Liveness check (200 if not deadlocked)
   - GET /metrics → Prometheus metrics endpoint

4. **Integration**:
   - Start Prometheus metrics server on port 9090 (configurable)
   - Instrument ProgressSyncer with metrics (track sync_attempts, sync_duration)
   - Instrument SyncWorker with metrics (track websocket_events, active_connections)
   - Add health check middleware to FastAPI app

Requirements:
- Health checks should timeout after 5 seconds max
- Use async HTTP requests for external checks (aiohttp)
- Write unit tests for health check logic (mock all external calls)
- Write integration test for /health endpoints
```

**Key Implementation Details:**
- Metrics are useful for Grafana dashboards
- Health checks used by Docker/K8s for container orchestration
- Separate liveness (is it running?) from readiness (is it ready to serve traffic?)

---

### Subagent 4: End-to-End Tests
**Estimated:** 2-3 hours
**Files to Create:**
- `tests/e2e/__init__.py`
- `tests/e2e/conftest.py` (E2E fixtures)
- `tests/e2e/test_full_sync_workflow.py` (Happy path scenarios)
- `tests/e2e/test_error_recovery.py` (Error scenarios)
- `tests/e2e/test_multi_user.py` (Multi-user isolation)

**Files to Modify:**
- `pytest.ini` or `pyproject.toml` (Add e2e markers)

**Tests:**
- Full workflow: ABS event → BookWyrm update
- Error recovery: Network failure → Retry → Success
- Multi-user: Concurrent syncs don't interfere
- Manual mapping: User creates mapping → Next sync uses it

**AI Agent Prompt:**
```
Create end-to-end test suite that validates the entire sync workflow:

1. **Test Infrastructure** (tests/e2e/conftest.py):
   - Mock Audiobookshelf server (aiohttp test server emitting WebSocket events)
   - Mock BookWyrm server (aiohttp test server accepting progress updates)
   - Test database (SQLite in-memory or temp file)
   - Background worker fixture (starts worker, yields, stops cleanly)
   - User fixtures (2-3 test users with different configs)

2. **Happy Path Tests** (tests/e2e/test_full_sync_workflow.py):
   - test_new_book_auto_matched_and_synced():
     * User starts listening to book with ISBN match
     * ABS emits progress event (25%)
     * Worker receives event → ProgressSyncer → BookMatcher → BookWyrm
     * Assert: BookMapping created, BookWyrm progress updated to 25%

   - test_existing_mapping_synced():
     * User has existing book mapping
     * ABS emits progress event (50%)
     * Worker syncs without matching
     * Assert: BookWyrm progress updated to 50%

   - test_finished_book_marked_complete():
     * User finishes book (isFinished=true)
     * Worker syncs with 100% progress
     * Assert: BookWyrm book marked as finished (not just 100%)

   - test_pause_detection_skips_sync():
     * User at 25% progress
     * Small progress change (26%) within pause threshold
     * Worker receives event but ProgressSyncer skips sync
     * Assert: No BookWyrm API call made

3. **Error Recovery Tests** (tests/e2e/test_error_recovery.py):
   - test_network_failure_retries():
     * Mock BookWyrm server returns 500 error
     * Worker retries with exponential backoff
     * Mock server recovers (returns 200)
     * Assert: Sync succeeds after retry

   - test_circuit_breaker_opens_after_failures():
     * Mock BookWyrm server always returns 500
     * Multiple sync attempts fail
     * Assert: Circuit breaker opens, subsequent calls fast-fail

   - test_dead_letter_queue_captures_failures():
     * Sync fails after max retries
     * Assert: Failed sync saved to dead_letter_queue table
     * Assert: Background retry task eventually succeeds

4. **Multi-User Tests** (tests/e2e/test_multi_user.py):
   - test_concurrent_users_isolated():
     * Two users listening to different books
     * Both emit progress events simultaneously
     * Assert: Both syncs succeed, no data leakage

   - test_same_book_different_users():
     * Two users listening to same book at different progress
     * Assert: Each user's progress tracked independently

5. **Manual Mapping Integration** (tests/e2e/test_manual_mapping.py):
   - test_manual_mapping_used_in_sync():
     * User creates manual mapping via API
     * ABS emits progress event for that book
     * Assert: Worker uses manual mapping (no auto-matching)

Requirements:
- Use pytest-asyncio for async test support
- Use pytest markers: @pytest.mark.e2e
- Tests should be runnable with: pytest tests/e2e -v --e2e
- Clean up resources after each test (close connections, delete temp DB)
- Mock external services (don't require real ABS or BookWyrm)
- Follow existing test patterns from tests/integration/
```

**Key Implementation Details:**
- E2E tests are slower (integration + mocking)
- Should run separately from unit tests (use markers)
- Focus on workflow validation, not edge cases

---

## File Ownership Matrix

| File | Subagent 1 | Subagent 2 | Subagent 3 | Subagent 4 |
|------|-----------|-----------|-----------|-----------|
| `src/worker/sync_worker.py` | ✅ Create | | | |
| `src/worker/event_router.py` | ✅ Create | | | |
| `src/utils/retry.py` | | ✅ Create | | |
| `src/utils/circuit_breaker.py` | | ✅ Create | | |
| `src/worker/dead_letter_queue.py` | | ✅ Create | | |
| `src/monitoring/metrics.py` | | | ✅ Create | |
| `src/monitoring/health.py` | | | ✅ Create | |
| `src/api/health.py` | | | ✅ Create | |
| `tests/e2e/*.py` | | | | ✅ Create |
| `src/main.py` | ✅ Modify | | ✅ Modify | |
| `src/sync/progress_syncer.py` | | ✅ Modify | ✅ Modify | |
| `src/database/models.py` | | ✅ Modify (add failed_syncs) | | |

**Conflict Resolution:**
- `src/main.py`: Subagent 1 adds worker startup, Subagent 3 adds health endpoints (non-overlapping)
- `src/sync/progress_syncer.py`: Subagent 2 adds retry logic, Subagent 3 adds metrics (non-overlapping)

---

## New Database Schema

### failed_syncs Table (Subagent 2)
```python
class FailedSync(Base):
    __tablename__ = "failed_syncs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    abs_library_item_id = Column(String(255), nullable=False)
    error_message = Column(Text)
    error_type = Column(String(100))  # e.g., "NetworkError", "AuthError"
    retry_count = Column(Integer, default=0)
    last_attempt = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved = Column(Boolean, default=False)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    user = relationship("User", back_populates="failed_syncs")
```

---

## New Configuration (Environment Variables)

```bash
# Worker Settings
WORKER_ENABLED=true
WORKER_RECONNECT_DELAY=5
WORKER_MAX_CONNECTIONS=10

# Retry Settings
RETRY_MAX_ATTEMPTS=3
RETRY_BASE_DELAY=1.0
RETRY_BACKOFF_EXPONENT=2.0

# Circuit Breaker Settings
CIRCUIT_BREAKER_FAILURE_THRESHOLD=5
CIRCUIT_BREAKER_RESET_TIMEOUT=60

# Dead Letter Queue
DLQ_RETRY_INTERVAL=300  # 5 minutes

# Monitoring
METRICS_ENABLED=true
METRICS_PORT=9090
HEALTH_CHECK_TIMEOUT=5
```

---

## Success Criteria

- ✅ Background worker connects to ABS WebSocket for all users
- ✅ Progress events route to ProgressSyncer correctly
- ✅ Network failures trigger retry with exponential backoff
- ✅ Circuit breaker prevents cascading failures
- ✅ Failed syncs saved to dead letter queue
- ✅ Health check endpoints return correct status
- ✅ Prometheus metrics track all sync operations
- ✅ E2E tests pass for happy path and error scenarios
- ✅ Multi-user syncs work concurrently without interference
- ✅ Manual mappings integrate with automatic sync

---

## Testing Strategy

### Unit Tests (Each Subagent)
- Mock all external dependencies
- Test individual components in isolation
- Aim for 90%+ coverage on new code

### Integration Tests (Subagent 4)
- Mock external services (ABS, BookWyrm)
- Test component interactions
- Verify error propagation

### E2E Tests (Subagent 4)
- Full workflow from WebSocket event to BookWyrm update
- Error recovery scenarios
- Multi-user scenarios

---

## Deployment Notes

After implementation:
1. Run migrations: `alembic upgrade head` (if using Alembic)
2. Set environment variables in `.env`
3. Start service: `uvicorn src.main:app --reload`
4. Verify health: `curl http://localhost:8000/health/ready`
5. Check metrics: `curl http://localhost:9090/metrics`
6. Monitor logs for WebSocket connections

---

## Next Phase After Integration

With integration complete, the service will be **functionally complete**:
- ✅ Real-time sync from ABS to BookWyrm
- ✅ Multi-user support
- ✅ Manual mapping UI (API)
- ✅ Error recovery
- ✅ Monitoring

Remaining work:
- **Web UI** (optional) - User-friendly dashboard
- **Authentication** - Protect API endpoints
- **Deployment** - Docker Compose, systemd, K8s manifests

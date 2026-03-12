# Monitoring Module Codemap

## Responsibility

This module provides production monitoring capabilities for the Abs2Wyrm service, including:

- **Health Checks**: Verify service dependencies (database, external services like BookWyrm, WebSocket connections)
- **Prometheus Metrics**: Expose metrics for sync operations, WebSocket events, circuit breaker states, and connection counts

The module enables operators to monitor service health and performance in production environments.

## Design

### Health Checker Pattern
- **HealthStatus Enum**: Three-state health model (healthy, degraded, unhealthy)
- **HealthChecker Class**: Async health check orchestrator that runs multiple checks and aggregates results
- **Timeout-based checks**: All external checks have configurable timeouts (default 5s)

### Metrics Instrumentation
- **Prometheus Client**: Uses `prometheus_client` library for metrics
- **Three metric types**:
  - Counters: `sync_attempts_total`, `websocket_events_total`
  - Histograms: `sync_duration_seconds`
  - Gauges: `active_websocket_connections`, `circuit_breaker_state`
- **Labels**: User ID and status/event type labels for granular queries

### Key Classes/Functions
| Name | Purpose |
|------|---------|
| `HealthChecker` | Runs async health checks on DB, external services, WebSockets |
| `HealthStatus` | Enum for health states |
| `MetricsInstrumentor` | Static helpers to track metrics programmatically |
| `start_metrics_server` | Starts Prometheus HTTP server on configurable port |
| `get_metrics_content` | Generates metrics in Prometheus format |

## Flow

### Health Check Flow
1. Operator calls `/health` endpoint (or similar)
2. `HealthChecker.perform_full_check()` runs checks in parallel:
   - Database: Executes `SELECT 1` to verify connectivity
   - WebSocket: Counts active connections from worker
   - External (BookWyrm): Sends HEAD request to instance URL
3. Aggregates results into overall status
4. Returns JSON with per-check statuses

### Metrics Flow
1. `start_metrics_server()` starts HTTP server on port 9090 (default)
2. Application code calls `MetricsInstrumentor` methods during operation:
   - `track_sync_attempt()` on sync completion
   - `track_websocket_event()` on WebSocket messages
   - `observe_sync_duration()` after sync finishes
   - `set_active_connections()` when connections change
   - `set_circuit_breaker_state()` on circuit breaker state changes
3. Prometheus scrapes `/metrics` endpoint periodically

## Integration

### Dependencies
- **Prometheus Client**: `prometheus_client` for metrics exposition
- **Async HTTP**: `aiohttp` for external service health checks
- **SQLAlchemy**: Database session factory for DB health checks

### Exported API
```python
from src.monitoring import (
    HealthChecker,      # Health check orchestrator
    HealthStatus,      # Status constants
    MetricsInstrumentor,  # Metrics tracking helpers
    start_metrics_server,  # Start Prometheus server
)
```

### Usage Example
```python
# Health checks
checker = HealthChecker(db_session_factory=get_db_session)
result = await checker.perform_full_check(worker=worker, bookwyrm_url="https://bookwyrm.example")

# Metrics tracking
MetricsInstrumentor.track_sync_attempt(user_id=123, success=True)
MetricsInstrumentor.set_active_connections(len(connections))
```

### External Integration
- Prometheus scrapes metrics on port 9090
- Health endpoint consumed by load balancers/orchestrators (Kubernetes liveness/readiness probes)

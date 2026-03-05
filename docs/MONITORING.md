# Monitoring & Events

## Health Endpoints

### Simple Health Check
```bash
curl http://localhost:8000/health

# Response: {"status": "healthy"}
```

### Detailed Status
```bash
curl http://localhost:8000/status

# Response: {
#   "status": "healthy",
#   "database": "connected",
#   "version": "1.0.0"
# }
```

### Prometheus Metrics
```bash
curl http://localhost:8000/metrics

# Metrics include:
# - sync_operations_total
# - sync_successes_total
# - sync_failures_total
# - books_created_total
# - books_completed_total
# - request_duration_seconds
```

For Grafana integration, scrape `http://localhost:8000/metrics` at regular intervals.

---

## Notifications via ntfy

Optional: Receive push notifications for important events.

### Setup

```bash
# In .env
ENABLE_NTFY=true
NTFY_URL=https://ntfy.sh/your-unique-topic-name
```

### Events

Notifications sent for:
- 📗 **Book added** - New book matched and added to BookWyrm
- ✅ **Book completed** - Reading finished, moved to "read" shelf
- ⚠️ **Sync failures** - BookWyrm API errors, authentication issues
- 🔐 **Auth errors** - Login failures, expired sessions

### Subscribe

- **Mobile:** Install ntfy app ([iOS](https://apps.apple.com/app/ntfy/id1625396347) / [Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy))
- **Web:** Visit `https://ntfy.sh/your-unique-topic-name`
- **Desktop:** `ntfy subscribe your-unique-topic-name`

---

## Webhooks

Optional: Send events to custom endpoints for integration with other services.

### Setup

```bash
# In .env
ENABLE_WEBHOOKS=true
WEBHOOK_URL=https://your-webhook-endpoint.com/sync-events
```

### Event Types

- `book.added` - New book matched and added
- `book.completed` - Book finished
- `progress.updated` - Progress synced to BookWyrm
- `sync.failed` - Sync operation failed

### Payload Example

```json
{
  "event": "book.completed",
  "timestamp": "2026-02-19T15:30:00Z",
  "user": "myusername",
  "book": {
    "title": "Project Hail Mary",
    "author": "Andy Weir",
    "abs_id": "dae3ab63-69e1-4634-84ce-64555c7129fe",
    "bookwyrm_id": 1894739
  }
}
```

---

## Logging

### Log Levels

Set `LOG_LEVEL` in `.env`:

```bash
LOG_LEVEL=DEBUG     # Verbose, all details
LOG_LEVEL=INFO      # General info (default)
LOG_LEVEL=WARNING   # Warnings and errors
LOG_LEVEL=ERROR     # Errors only
LOG_LEVEL=CRITICAL  # Critical only
```

### View Logs

```bash
# Real-time logs
docker-compose logs -f audiobook-sync

# Last 100 lines
docker logs audiobook-sync --tail 100

# Search logs
docker logs audiobook-sync | grep -i error

# Export to file
docker logs audiobook-sync > sync.log 2>&1
```

### Common Log Searches

```bash
# Find authentication errors
docker logs audiobook-sync | grep -i "auth"

# Find book matching issues
docker logs audiobook-sync | grep "No mapping"

# Find API errors
docker logs audiobook-sync | grep -i "error.*api"

# Find specific book
docker logs audiobook-sync | grep "Project Hail Mary"
```

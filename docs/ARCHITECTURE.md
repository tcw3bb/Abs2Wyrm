# System Architecture

**Project**: Audiobookshelf to BookWyrm Sync  
**Version**: 1.0  
**Date**: February 8, 2026

---

## Architecture Overview

```
┌─────────────────────┐       WebSocket        ┌──────────────────────────┐
│  Audiobookshelf     │◄──────────────────────┤                          │
│  (home network)     │    progress events     │                          │
│  - Port: 8080       │                        │  Docker Container        │
│  - Protocol: HTTP   │                        │  abs-bookwyrm-sync       │
└─────────────────────┘                        │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  FastAPI Service    │ │
┌────────────────────┐   HTTPS + Session       │  │  - User Management │ │
│  BookWyrm Instance │◄──────────────────────┤  │  - WebSocket Client │ │
│  (your server)     │   Cookie + CSRF         │  │  - BookWyrm Client  │ │
│  - Domain: custom  │                        │  │  - Book Matcher     │ │
│  - Protocol: HTTPS │                        │  │  - Progress Syncer  │ │
└────────────────────┘                        │  │  - Manual Mapping   │ │
                                                │  │  - Monitoring       │ │
                                                │  └────────────────────┘ │
                                                │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  SQLite Database   │ │
                                                │  │  - Users           │ │
                                                │  │  - Book mappings   │ │
                                                │  │  - Sync state      │ │
                                                │  │  - Sync logs       │ │
                                                │  └────────────────────┘ │
                                                │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  Monitoring        │ │
                                                │  │  - Prometheus      │ │
                                                │  │  - ntfy alerts     │ │
                                                │  │  - Webhooks        │ │
                                                │  └────────────────────┘ │
                                                └──────────────────────────┘

Network Layout:
  - Audiobookshelf       : 192.168.1.100:8080
  - Sync Service         : 192.168.1.100:8000
  - BookWyrm (optional)  : 192.168.1.100:4000 or public HTTPS domain
```

---

## Data Flow

### 1. User Starts Listening

```
User opens ShelfPlayer app
    ↓
Starts playing audiobook
    ↓
ShelfPlayer sends progress to ABS (every 10-30s)
    ↓
ABS emits WebSocket event: user_media_progress_updated
    ↓
Sync Service receives event
    ↓
Routes to appropriate user's sync handler
```

### 2. New Book Detection

```
Progress event received
    ↓
Check database: Does mapping exist for (user_id, library_item_id)?
    ↓
NO → New book detected
    ↓
Fetch ABS metadata (title, author, ISBN, ASIN)
    ↓
BookMatcher searches BookWyrm
    ├─ Try ISBN match (confidence: 100%)
    ├─ Try ASIN match (confidence: 95%)
    └─ Try fuzzy title+author (confidence: 70-90%)
    ↓
Match found with confidence ≥ 90%?
    ├─ YES → Auto-add to BookWyrm "reading" shelf
    │         Save mapping to database
    │         Send ntfy notification
    └─ NO  → Log for manual review
              Send ntfy alert
              Continue monitoring (don't sync)
```

### 3. Progress Update Flow

```
Progress event received
    ↓
Mapping exists? → YES
    ↓
Calculate progress percentage: (current_time / duration) * 100
    ↓
Check sync triggers:
  - Progress delta ≥ 5% since last sync?
  - Inactivity ≥ 2 minutes (pause detected)?
  - isFinished = true (book completed)?
  - Minimum interval elapsed (60 seconds)?
    ↓
Should sync? → YES
    ↓
Get BookWyrm session for user
    ↓
Extract CSRF token from session
    ↓
POST to /reading-status/update with form data:
  {
    'book': bookwyrm_book_id,
    'progress': percentage,
    'progress_mode': 'PCT',
    'csrfmiddlewaretoken': csrf_token
  }
    ↓
Success?
  ├─ YES → Update sync_state in database
  │         Log success
  │         Update Prometheus metrics
  └─ NO  → Retry with exponential backoff
            Log error
            Send ntfy alert if max retries exceeded
```

### 4. Book Completion Flow

```
Progress event with isFinished=true OR progress ≥ 1.0
    ↓
Calculate progress: 100%
    ↓
Update progress to 100%
    ↓
POST to /reading-status/finish with CSRF token
    ↓
Update sync_state:
  - last_synced_progress = 1.0
  - bookwyrm_reading_status = 'read'
    ↓
Send ntfy notification: "Completed: [book title]"
    ↓
Log completion
```

---

## Component Architecture

### Core Components

```
src/
├── main.py                      # FastAPI entry point
├── config.py                    # Pydantic settings
│
├── database/
│   ├── models.py                # SQLAlchemy models
│   ├── session.py               # Session manager
│   └── encryption.py            # Secret encryption (Fernet)
│
├── audiobookshelf/
│   ├── client.py                # WebSocket client
│   ├── models.py                # ABS data models
│   └── exceptions.py            # ABS errors
│
├── bookwyrm/
│   ├── client.py                # Session-based HTTP client
│   ├── session_manager.py       # Session + CSRF handling
│   ├── models.py                # BookWyrm data models
│   └── exceptions.py            # BookWyrm errors
│
├── book_matcher/
│   ├── matcher.py               # Multi-strategy matching
│   ├── normalizer.py            # Text normalization
│   └── confidence.py            # Confidence scoring
│
├── sync/
│   ├── progress_syncer.py       # Main sync orchestrator
│   ├── pause_detector.py        # Pause detection logic
│   ├── rate_limiter.py          # Rate limiting
│   └── conflict_resolver.py     # Handle conflicts
│
├── api/
│   ├── users.py                 # User management endpoints
│   ├── mappings.py              # Manual mapping endpoints
│   ├── sync_history.py          # Sync history API
│   ├── health.py                # Health checks
│   └── dashboard.py             # Dashboard stats
│
├── monitoring/
│   ├── metrics.py               # Prometheus metrics
│   ├── ntfy_client.py           # ntfy notifications
│   └── webhooks.py              # Webhook support
│
├── cli/
│   ├── import_books.py          # Import/backfill utility
│   ├── export_data.py           # Export mappings/history
│   └── backup.py                # Backup/restore
│
└── utils/
    ├── logger.py                # Logging setup
    ├── retry.py                 # Retry logic
    └── time_utils.py            # Time conversion
```

---

## Database Schema

### Users Table

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abs_username TEXT UNIQUE NOT NULL,
    abs_password_encrypted TEXT NOT NULL,      -- Fernet encrypted
    bookwyrm_domain TEXT NOT NULL,
    bookwyrm_username TEXT NOT NULL,
    bookwyrm_session_encrypted TEXT,           -- Encrypted session cookie
    bookwyrm_csrf_token TEXT,
    session_expires_at DATETIME,
    auto_add_books BOOLEAN DEFAULT 1,
    sync_on_pause BOOLEAN DEFAULT 1,
    sync_on_completion BOOLEAN DEFAULT 1,
    pause_detection_minutes INTEGER DEFAULT 2,
    min_progress_change INTEGER DEFAULT 5,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(abs_username, bookwyrm_domain)
);
```

### BookMappings Table

```sql
CREATE TABLE book_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    abs_library_item_id TEXT NOT NULL,
    bookwyrm_book_id TEXT NOT NULL,
    bookwyrm_edition_id TEXT,
    
    -- ABS metadata
    abs_title TEXT,
    abs_author TEXT,
    abs_isbn TEXT,
    abs_asin TEXT,
    abs_duration REAL,                         -- seconds
    
    -- BookWyrm metadata
    bookwyrm_title TEXT,
    bookwyrm_author TEXT,
    
    -- Matching info
    match_strategy TEXT,                       -- 'isbn', 'asin', 'fuzzy'
    confidence REAL DEFAULT 0.0,               -- 0.0-1.0
    is_manual BOOLEAN DEFAULT 0,               -- Manual mapping?
    
    matched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(user_id, abs_library_item_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_book_mappings_user_abs ON book_mappings(user_id, abs_library_item_id);
CREATE INDEX idx_book_mappings_bookwyrm ON book_mappings(bookwyrm_book_id);
```

### SyncState Table

```sql
CREATE TABLE sync_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    abs_library_item_id TEXT NOT NULL,
    
    last_synced_progress REAL DEFAULT 0.0,     -- 0.0-1.0
    last_synced_at DATETIME,
    last_activity_at DATETIME,
    
    bookwyrm_reading_status TEXT,              -- 'to-read', 'reading', 'read', 'stopped'
    current_percentage INTEGER DEFAULT 0,       -- 0-100
    
    sync_count INTEGER DEFAULT 0,
    error_count INTEGER DEFAULT 0,
    last_error TEXT,
    last_error_at DATETIME,
    
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    UNIQUE(user_id, abs_library_item_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id, abs_library_item_id) 
        REFERENCES book_mappings(user_id, abs_library_item_id) ON DELETE CASCADE
);

CREATE INDEX idx_sync_state_user_abs ON sync_state(user_id, abs_library_item_id);
CREATE INDEX idx_sync_state_active ON sync_state(is_active, last_activity_at);
```

### SyncLogs Table

```sql
CREATE TABLE sync_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    abs_library_item_id TEXT,
    bookwyrm_book_id TEXT,
    
    operation TEXT NOT NULL,                   -- 'add_book', 'update_progress', 'finish_book', 'error'
    status TEXT NOT NULL,                      -- 'success', 'failed', 'retry'
    
    progress_before REAL,
    progress_after REAL,
    
    message TEXT,
    error_details TEXT,
    
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX idx_sync_logs_user ON sync_logs(user_id);
CREATE INDEX idx_sync_logs_created ON sync_logs(created_at);
CREATE INDEX idx_sync_logs_status ON sync_logs(status);
```

---

## API Endpoints

### Health & Status

```
GET /health                      # Health check
GET /status                      # Service status
GET /metrics                     # Prometheus metrics
```

### User Management

```
POST /api/users                  # Create user
GET /api/users                   # List users
GET /api/users/{id}              # Get user
PUT /api/users/{id}              # Update user
DELETE /api/users/{id}           # Deactivate user
```

### Book Mappings

```
GET /api/mappings                # List all mappings (filtered by user)
GET /api/mappings/{id}           # Get specific mapping
POST /api/mappings               # Create manual mapping
PUT /api/mappings/{id}           # Update mapping
DELETE /api/mappings/{id}        # Delete mapping

GET /api/unmatched-books         # Books without mappings
GET /api/search-suggestions/{abs_id}  # Search suggestions for manual matching
```

### Sync History

```
GET /api/sync-history            # Get sync history (paginated)
GET /api/sync-history/{book_id}  # Get history for specific book
GET /api/sync-stats              # Get sync statistics
```

### Dashboard

```
GET /api/dashboard/stats         # Overall statistics
GET /api/dashboard/recent-syncs  # Recent sync activity
GET /api/dashboard/errors        # Recent errors
GET /api/dashboard/users         # User activity summary
```

---

## Security Architecture

### Secret Encryption

```python
from cryptography.fernet import Fernet

# Generate key (store in environment)
encryption_key = Fernet.generate_key()

# Encrypt sensitive data
fernet = Fernet(encryption_key)
encrypted = fernet.encrypt(password.encode())

# Decrypt when needed
decrypted = fernet.decrypt(encrypted).decode()
```

**Encrypted Fields**:
- User passwords (ABS)
- BookWyrm session cookies
- API tokens (if added later)

### Session Management

**Session Lifecycle**:
1. Login to BookWyrm → Store session cookie (encrypted)
2. Use session for all requests → Include CSRF token
3. Detect expiration → Re-login automatically
4. Refresh session periodically

### Rate Limiting

**Request Throttling**:
```python
# Per-user rate limits
rate_limits = {
    'bookwyrm_requests_per_minute': 30,
    'bookwyrm_requests_per_hour': 500,
    'min_request_interval': 2.0  # seconds
}
```

**Backoff Strategy**:
- 429 response → Exponential backoff
- Respect `Retry-After` header
- Log rate limit events
- Alert via ntfy if persistent

---

## Monitoring Architecture

### Prometheus Metrics

**Counters**:
- `sync_operations_total{status, operation}` - Total sync operations
- `book_matches_total{strategy, confidence_level}` - Book matches
- `errors_total{component, error_type}` - Errors

**Histograms**:
- `sync_duration_seconds` - Sync operation latency
- `book_match_duration_seconds` - Matching latency

**Gauges**:
- `active_syncs` - Currently syncing books
- `total_users` - Active users
- `total_mappings` - Total book mappings
- `session_expiry_seconds` - Time until session expires

### ntfy Notifications

**Alert Types**:
- **Success**: Book added, Book completed
- **Warning**: Low confidence match, Rate limit approaching
- **Error**: Sync failed, Authentication failed, Connection lost
- **Info**: Daily summary, Weekly statistics

**Configuration**:
```env
NTFY_URL=https://ntfy.sh/your-topic
NTFY_PRIORITY=default
NTFY_TAGS=audiobook,sync
```

### Webhook Support

**Webhook Events**:
- `book.added` - New book mapped
- `book.completed` - Book finished
- `sync.failed` - Sync operation failed
- `user.added` - New user created

**Payload Format**:
```json
{
  "event": "book.added",
  "timestamp": "2026-02-08T12:00:00Z",
  "user_id": 1,
  "data": {
    "abs_title": "The Hobbit",
    "bookwyrm_title": "The Hobbit",
    "confidence": 1.0,
    "strategy": "isbn"
  }
}
```

---

## Deployment Architecture

### Docker Compose Setup

```yaml
version: '3.8'

services:
  sync-service:
    build: .
    container_name: abs-bookwyrm-sync
    environment:
      - DATABASE_PATH=/data/sync.db
      - LOG_PATH=/data/logs/sync.log
      - ENCRYPTION_KEY=${ENCRYPTION_KEY}
    volumes:
      - ./data:/data
      - ./logs:/data/logs
    ports:
      - "8000:8000"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # Optional: Local BookWyrm instance
  bookwyrm:
    image: ghcr.io/bookwyrm-social/bookwyrm:latest
    # ... BookWyrm configuration
```

### File System Layout

```
/opt/abs-bookwyrm-sync/
├── docker-compose.yml
├── Dockerfile
├── .env                         # Environment variables (secrets)
├── data/
│   ├── sync.db                  # SQLite database
│   └── backups/                 # Automated backups
└── logs/
    ├── sync.log                 # Application logs
    └── sync.log.1               # Rotated logs
```

---

## Performance Considerations

### Optimization Strategies

**WebSocket Connection**:
- Single persistent connection per ABS instance
- Automatic reconnection with exponential backoff
- Connection pooling for multiple users

**Database**:
- Indexed queries for fast lookups
- Batch inserts for sync logs
- Periodic vacuum for SQLite optimization

**HTTP Requests**:
- Session reuse (keep-alive)
- Request throttling to avoid rate limits
- Async operations for concurrent users

**Memory Management**:
- LRU cache for frequently accessed mappings
- Periodic cleanup of old sync logs
- Streaming for large export operations

---

## Scalability

### Current Capacity
- **Users**: Up to 50 concurrent users
- **Books**: Unlimited book mappings
- **Sync Rate**: ~30 operations/minute per user

### Scaling Options
1. **Horizontal**: Multiple sync service instances (shared database)
2. **Database**: Migrate to PostgreSQL for high load
3. **Caching**: Add Redis for session management
4. **Queue**: Add Celery for async task processing

---

**Architecture Status**: ✅ Reviewed and approved for implementation

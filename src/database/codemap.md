# Database Module Codemap

## Responsibility

The database module provides the data persistence layer for the Abs2Wyrm application. It handles:

- **User management**: Storing user credentials (Audiobookshelf and BookWyrm), API keys, and sync preferences
- **Book mapping**: Tracking links between Audiobookshelf library items and BookWyrm books with confidence scores
- **Sync state tracking**: Recording last sync times and progress to detect changes and prevent duplicate syncs
- **Audit logging**: Security event tracking for authentication, permissions, and data access
- **Data encryption**: Fernet-based encryption for sensitive data (passwords, sessions)
- **Multi-user isolation**: Row-Level Security (RLS) for PostgreSQL to ensure users can only access their own data

## Design

### Models (SQLAlchemy 2.0)

| Model | Purpose |
|-------|---------|
| `User` | User credentials, preferences, relationships to all other entities |
| `BookMapping` | Links ABS items to BookWyrm books with confidence scores |
| `SyncState` | Per-book sync tracking (last sync time, progress, count) |
| `SyncLog` | History of all sync operations for debugging |
| `FailedSync` | Dead letter queue for failed syncs after retries |
| `AuditLog` | Security event logging (auth attempts, access, changes) |
| `BookCreateRequest` | Approval workflow for creating books in BookWyrm |

### Key Patterns

1. **Async SQLAlchemy**: All database operations use async/await with `AsyncSession`
2. **Multi-database support**: SQLite (default) with optional PostgreSQL for RLS
3. **Fernet encryption**: Passwords and sessions encrypted at rest
4. **RLS policies**: PostgreSQL-specific row-level security for defense in depth
5. **Cascading deletes**: User deletion removes all related data (book mappings, sync states, logs)
6. **Unique constraints**: Prevent duplicate mappings/sync states per user per book

### Configuration

- `DATABASE_URL` or `DATABASE_PATH` environment variables
- Connection pooling for PostgreSQL (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`)
- Query timeout via `DB_QUERY_TIMEOUT_SECONDS`

## Flow

### Database Initialization

1. `init_db()` creates all tables from models via `Base.metadata.create_all`
2. Migrations run separately for schema changes (001-008 in `/migrations/`)
3. For PostgreSQL: RLS policies can be enabled via `rls_policies.py`

### Session Management

1. FastAPI dependency `get_db()` provides `AsyncSession` per request
2. Automatic commit on success, rollback on exception
3. RLS context set via `set_rls_user_context()` for PostgreSQL

### Data Flow

```
Request → get_db() → RLS context (PostgreSQL) → Query models → Commit/Rollback
                                    ↓
                    session.execute(text("SET LOCAL app.current_user_id = :id"))
```

### Encryption Flow

```
User password → encrypt_password() → Fernet.encrypt() → Store as bytes
Stored bytes → decrypt_password() → Fernet.decrypt() → Plaintext
```

## Integration

### Exported Symbols (`__init__.py`)

```python
from src.database import (
    Base, User, BookMapping, SyncState, SyncLog,
    get_db, init_db, close_db,
    encrypt_password, decrypt_password,
    encrypt_session, decrypt_session,
    EncryptionError,
)
```

### Used By

- **API routes** (`/src/routes/`): User authentication, book mapping CRUD, sync operations
- **Services** (`/src/services/`): Sync logic reads/writes BookMapping, SyncState, SyncLog
- **Auth** (`/src/auth/`): Credential storage and session management
- **Config**: Settings import `DATABASE_URL` and `ENCRYPTION_KEY`

### Migrations

Schema changes tracked in `/migrations/`:
- 001: API keys table
- 002: Session timestamps
- 003: Enable RLS
- 004: Audit logs
- 005: ABS API key field
- 006: API key prefix for O(1) lookup
- 007: Book create requests
- 008: RLS for book create requests

# Phase 4.5: Multi-User Support - Implementation Plan

**Status**: Ready for Implementation  
**Created**: February 10, 2026  
**Estimated Time**: 4-6 hours (2-3 hours with parallel subagents)

---

## Overview

Implement multi-user support to allow multiple users to sync their audiobook progress independently. The database schema already supports multi-user (user_id foreign keys), so this phase focuses on:

1. User management API endpoints
2. Per-user configuration storage
3. User isolation in sync logic
4. Comprehensive testing

---

## Prerequisites

- ✅ Phase 1: Database models with user_id fields
- ✅ Phase 4: BookWyrm client with session management
- ✅ Phase 5: Book matching logic
- ✅ Phase 6: Progress sync logic (already accepts user_id)

---

## Architecture

### Multi-User Data Flow

```
User 1 (ABS) → WebSocket Event → ProgressSyncer(user_id=1) → BookWyrm (User 1 session)
User 2 (ABS) → WebSocket Event → ProgressSyncer(user_id=2) → BookWyrm (User 2 session)
```

### Database Schema (Already Exists)

```sql
-- Users table
users (
  id, abs_username, abs_password_encrypted,
  bookwyrm_username, bookwyrm_password_encrypted,
  auto_add_books, pause_detection_minutes, min_progress_change
)

-- BookMappings table (per-user)
book_mappings (
  id, user_id, abs_library_item_id, bookwyrm_book_id,
  UNIQUE(user_id, abs_library_item_id)
)

-- SyncState table (per-user)
sync_state (
  id, user_id, book_mapping_id, last_progress, last_sync_time
)
```

---

## Implementation Tasks

### Task 1: User Management API (Agent 1)

**Files to Create/Modify**:
- `src/api/users.py` (NEW - 250-300 lines)
- `src/schemas/users.py` (NEW - 100-150 lines)

**API Endpoints**:

```python
# POST /api/users - Create new user
# Request:
{
  "abs_username": "john_abs",
  "abs_password": "secret123",
  "bookwyrm_username": "john_bw",
  "bookwyrm_password": "secret456",
  "auto_add_books": true,
  "pause_detection_minutes": 2,
  "min_progress_change": 5
}
# Response: UserResponse (no passwords)

# GET /api/users - List all users
# Response: List[UserResponse]

# GET /api/users/{user_id} - Get single user
# Response: UserResponse

# PUT /api/users/{user_id} - Update user
# Request: UserUpdateRequest (optional fields)
# Response: UserResponse

# DELETE /api/users/{user_id} - Deactivate user
# Response: 204 No Content
```

**Validation Requirements**:
- All usernames must be non-empty strings
- Passwords encrypted before storage (use existing Fernet)
- auto_add_books defaults to True
- pause_detection_minutes must be > 0
- min_progress_change must be 0-100

**Security**:
- Never return encrypted passwords in responses
- Validate all inputs with Pydantic schemas
- Use database transactions for user creation

**Prompt for Subagent 1**:

```
You are implementing the User Management API for the Audiobookshelf to BookWyrm sync service.

CONTEXT:
- Project: Audiobook progress sync service (ABS → BookWyrm)
- Database: SQLAlchemy with async sessions
- Encryption: Fernet (already available in src/database/encryption.py)
- User model: Already exists in src/database/models.py

YOUR TASK:
Create user management API endpoints with the following requirements:

FILES TO CREATE:
1. src/api/users.py - FastAPI router with CRUD endpoints
2. src/schemas/users.py - Pydantic request/response models

API ENDPOINTS TO IMPLEMENT:
- POST /api/users - Create new user (encrypt passwords before storing)
- GET /api/users - List all users (exclude passwords from response)
- GET /api/users/{user_id} - Get single user by ID
- PUT /api/users/{user_id} - Update user (partial updates allowed)
- DELETE /api/users/{user_id} - Delete user (cascade deletes mappings/sync state)

REQUIREMENTS:
1. Use Pydantic schemas for validation
2. Encrypt passwords using src/database/encryption.py encrypt_field()
3. Never return encrypted passwords in API responses
4. Use async database sessions (from src/database.session import get_db)
5. Return appropriate HTTP status codes (200, 201, 204, 404, 400)
6. Add error handling for duplicate usernames, missing users, etc.
7. Use FastAPI dependency injection for database sessions
8. Follow existing code style (see src/api/health.py for examples)

VALIDATION RULES:
- abs_username: required, non-empty string
- abs_password: required, min 8 chars
- bookwyrm_username: required, non-empty string
- bookwyrm_password: required, min 8 chars
- auto_add_books: optional, defaults to True
- pause_detection_minutes: optional, must be > 0, defaults to 2
- min_progress_change: optional, must be 0-100, defaults to 5

SECURITY:
- Encrypt all passwords before storing in database
- Decrypt passwords only when needed (e.g., for BookWyrm login)
- Never log passwords or encrypted passwords
- Use HTTPS in production (already configured)

CODE STYLE:
- Black formatting (line length 88)
- Type hints on all functions
- Google-style docstrings
- Import order: stdlib → third-party → local

TESTING:
After implementation, write unit tests in tests/unit/test_users_api.py:
- Test create user (success + validation errors)
- Test list users (empty + multiple users)
- Test get user (success + not found)
- Test update user (partial + full updates)
- Test delete user (success + cascade deletes)
- Test password encryption (passwords never exposed)
- Aim for 90%+ coverage

Run tests with:
pytest tests/unit/test_users_api.py -v --cov=src/api/users --cov=src/schemas/users

DO NOT:
- Implement user authentication/authorization (that's Task 2)
- Modify existing database models
- Create new database tables
- Work on files other than src/api/users.py and src/schemas/users.py

When complete, respond with:
✅ Task 1 Complete
- Created src/api/users.py (X lines, Y endpoints)
- Created src/schemas/users.py (Z lines, N models)
- All tests passing (X tests, Y% coverage)
- Black formatted, flake8 clean
```

---

### Task 2: Per-User Configuration Management (Agent 2)

**Files to Create/Modify**:
- `src/config/user_config.py` (NEW - 150-200 lines)
- `tests/unit/test_user_config.py` (NEW - 300-400 lines)

**Configuration Manager**:

```python
class UserConfigManager:
    """Manages per-user sync configuration."""
    
    async def get_config(self, user_id: int) -> UserConfig:
        """Get configuration for a user (from DB)."""
        pass
    
    async def update_config(
        self, user_id: int, **kwargs
    ) -> UserConfig:
        """Update user configuration."""
        pass
    
    def get_pause_threshold(self, user_id: int) -> int:
        """Get pause detection threshold for user."""
        pass
    
    def get_min_progress_change(self, user_id: int) -> int:
        """Get minimum progress change for user."""
        pass
    
    def should_auto_add_books(self, user_id: int) -> bool:
        """Check if user has auto-add enabled."""
        pass
```

**Integration Points**:
- Used by ProgressSyncer to get user-specific settings
- Used by PauseDetector for per-user thresholds
- Caches config in memory (invalidate on update)

**Prompt for Subagent 2**:

```
You are implementing the Per-User Configuration Manager for the Audiobookshelf to BookWyrm sync service.

CONTEXT:
- Project: Audiobook progress sync service (ABS → BookWyrm)
- Database: User table already has config fields (auto_add_books, pause_detection_minutes, min_progress_change)
- Existing modules: src/sync/progress_syncer.py, src/sync/pause_detector.py

YOUR TASK:
Create a configuration manager that provides per-user sync settings with caching.

FILES TO CREATE:
1. src/config/user_config.py - UserConfigManager class
2. tests/unit/test_user_config.py - Comprehensive tests

REQUIREMENTS:

UserConfigManager class should provide:
1. async get_config(user_id: int) -> UserConfig
   - Fetch user config from database
   - Cache in memory (dict keyed by user_id)
   - Return Pydantic UserConfig model

2. async update_config(user_id: int, **kwargs) -> UserConfig
   - Update user config in database
   - Invalidate cache for this user
   - Return updated UserConfig

3. get_pause_threshold(user_id: int) -> int
   - Return pause_detection_minutes for user
   - Use cached config if available
   - Raise error if user not found

4. get_min_progress_change(user_id: int) -> int
   - Return min_progress_change for user
   - Use cached config if available

5. should_auto_add_books(user_id: int) -> bool
   - Return auto_add_books for user
   - Use cached config if available

6. invalidate_cache(user_id: int)
   - Clear cached config for user

CACHING STRATEGY:
- Use simple dict: {user_id: UserConfig}
- Cache populated on first get_config()
- Cache invalidated on update_config()
- Thread-safe not required (single event loop)

PYDANTIC MODEL:
class UserConfig(BaseModel):
    user_id: int
    auto_add_books: bool
    pause_detection_minutes: int
    min_progress_change: int

ERROR HANDLING:
- Raise ValueError if user_id not found
- Log cache hits/misses (DEBUG level)
- Handle database errors gracefully

INTEGRATION:
This will be used by:
- ProgressSyncer (check should_auto_add_books)
- PauseDetector (get pause_threshold, min_progress_change)
- WebSocket handler (get config for each user)

CODE STYLE:
- Black formatting (line length 88)
- Type hints on all functions
- Google-style docstrings
- Async where needed (database calls)

TESTING:
Write comprehensive tests in tests/unit/test_user_config.py:
- Test get_config (cache hit + miss)
- Test update_config (invalidates cache)
- Test get_pause_threshold
- Test get_min_progress_change
- Test should_auto_add_books
- Test cache invalidation
- Test error handling (user not found)
- Aim for 95%+ coverage

Run tests with:
pytest tests/unit/test_user_config.py -v --cov=src/config/user_config

DO NOT:
- Modify database models
- Modify ProgressSyncer or PauseDetector (that's Task 3)
- Implement complex caching (just use dict)
- Work on API endpoints (that's Task 1)

When complete, respond with:
✅ Task 2 Complete
- Created src/config/user_config.py (X lines)
- Created tests/unit/test_user_config.py (Y tests, Z% coverage)
- All tests passing
- Black formatted, flake8 clean
```

---

### Task 3: Integration & Testing (Main Agent)

**Files to Modify**:
- `src/main.py` - Register users router
- `src/sync/progress_syncer.py` - Use UserConfigManager
- `src/audiobookshelf/client.py` - Support multiple user sessions
- `tests/integration/test_multi_user_sync.py` (NEW)

**Integration Steps**:

1. **Register Users Router**:
```python
# src/main.py
from src.api.users import router as users_router
app.include_router(users_router, prefix="/api")
```

2. **Update ProgressSyncer**:
```python
# src/sync/progress_syncer.py
from src.config.user_config import UserConfigManager

class ProgressSyncer:
    def __init__(self, ..., config_manager: UserConfigManager):
        self.config_manager = config_manager
    
    async def sync_progress(self, user_id: int, ...):
        config = await self.config_manager.get_config(user_id)
        auto_add = config.auto_add_books
        # Use config.pause_detection_minutes, etc.
```

3. **Update PauseDetector**:
```python
# src/sync/pause_detector.py
class PauseDetector:
    def __init__(self, config_manager: UserConfigManager):
        self.config_manager = config_manager
    
    def should_sync(self, user_id: int, ...):
        threshold = self.config_manager.get_pause_threshold(user_id)
        min_change = self.config_manager.get_min_progress_change(user_id)
```

4. **Integration Tests**:
- Create 2 users with different settings
- Sync progress for User 1 (auto_add=True)
- Sync progress for User 2 (auto_add=False)
- Verify data isolation (User 1 mappings != User 2 mappings)
- Test concurrent syncs (both users at same time)

**Prompt for Main Agent** (self-directed):

```
INTEGRATION TASK:

1. Wait for Subagent 1 and Subagent 2 to complete
2. Review their code for quality and correctness
3. Register users router in src/main.py
4. Update ProgressSyncer to use UserConfigManager
5. Update PauseDetector to use UserConfigManager
6. Write integration tests (test_multi_user_sync.py)
7. Run all tests and verify 90%+ coverage
8. Update MASTER_TODO.md
9. Create PHASE4.5_COMPLETION_SUMMARY.md
```

---

## Testing Strategy

### Unit Tests (Subagents)

**Agent 1 - User API Tests** (30-40 tests):
- Create user (success, validation errors, duplicate username)
- List users (empty, single, multiple)
- Get user (success, not found)
- Update user (partial, full, not found)
- Delete user (success, cascade, not found)
- Password encryption (never exposed in responses)

**Agent 2 - Config Manager Tests** (20-30 tests):
- Get config (cache hit, cache miss)
- Update config (success, invalidates cache)
- Get pause threshold (cached, uncached)
- Get min progress change
- Should auto add books
- Cache invalidation
- Error handling (user not found)

### Integration Tests (Main Agent)

**Multi-User Sync Tests** (10-15 tests):
- Two users sync different books simultaneously
- Two users sync same book (different progress)
- User 1 auto-add enabled, User 2 disabled
- User 1 pause threshold 2 min, User 2 threshold 5 min
- User data isolation (mappings, sync state)
- Update user config and verify sync behavior changes

### Coverage Goals

- User API: 90%+
- Config Manager: 95%+
- Overall Phase 4.5: 90%+

---

## Success Criteria

- [ ] User management API created (5 endpoints)
- [ ] All API endpoints tested (30+ tests)
- [ ] Per-user configuration manager created
- [ ] Config manager tested (20+ tests)
- [ ] ProgressSyncer updated to use per-user config
- [ ] PauseDetector updated to use per-user config
- [ ] Integration tests passing (10+ tests)
- [ ] 90%+ test coverage for Phase 4.5 code
- [ ] Black formatted, flake8 clean
- [ ] No regressions (all existing tests still pass)
- [ ] MASTER_TODO.md updated
- [ ] PHASE4.5_COMPLETION_SUMMARY.md created

---

## Execution Plan (Parallel Subagents)

### Phase 1: Parallel Implementation (1.5 hours)

**Subagent 1**: User Management API  
**Subagent 2**: Config Manager  
**Main Agent**: Plan review, prep integration

### Phase 2: Integration (1 hour)

**Main Agent**:
- Review subagent code
- Register users router
- Update ProgressSyncer
- Update PauseDetector

### Phase 3: Testing (1 hour)

**Main Agent**:
- Write integration tests
- Run full test suite
- Fix any issues
- Generate coverage report

### Phase 4: Documentation (0.5 hours)

**Main Agent**:
- Update MASTER_TODO.md
- Create PHASE4.5_COMPLETION_SUMMARY.md
- Update README if needed

**Total Estimated Time**: 4 hours (vs 6-8 hours sequential)

---

## Dependencies

### Existing Code to Reuse

- `src/database/models.py` - User model (already exists)
- `src/database/encryption.py` - Password encryption (already exists)
- `src/database/session.py` - Database sessions (already exists)
- `src/api/health.py` - API endpoint examples (already exists)
- `src/sync/progress_syncer.py` - Accepts user_id parameter (already ready)
- `src/sync/pause_detector.py` - Ready for per-user thresholds

### No Database Migrations Needed

User table already has all required fields:
- abs_username, abs_password_encrypted
- bookwyrm_username, bookwyrm_password_encrypted
- auto_add_books, pause_detection_minutes, min_progress_change

---

## Risk Mitigation

### Risk 1: Subagent Code Conflicts
- **Mitigation**: Assign completely separate files to each agent
- **Files Agent 1**: src/api/users.py, src/schemas/users.py
- **Files Agent 2**: src/config/user_config.py, tests/unit/test_user_config.py

### Risk 2: Integration Issues
- **Mitigation**: Main agent reviews all code before integration
- **Strategy**: Run tests after each integration step

### Risk 3: Test Coverage Gaps
- **Mitigation**: Each agent writes comprehensive tests
- **Target**: 90%+ coverage enforced

---

## Post-Phase 4.5 Next Steps

After Phase 4.5 completion, the next logical phases are:

1. **Phase 6.5**: Manual Mapping API (optional, for UX)
2. **Integration Phase**: Wire WebSocket → ProgressSyncer
3. **Phase 7.5**: Monitoring & Alerts
4. **Phase 9**: End-to-End Testing

---

## Notes

- Multi-user support is ESSENTIAL before production
- Database schema already designed for multi-user
- ProgressSyncer already accepts user_id parameter
- No schema migrations required
- Use parallel subagents to save 40-50% implementation time

---

**Ready to Start**: Yes  
**Blockers**: None  
**Estimated Completion**: 4 hours from start

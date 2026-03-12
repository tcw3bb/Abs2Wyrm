# Auth Module Codemap

## Responsibility

The auth module provides API key-based authentication for the FastAPI application. It handles:
- Secure API key creation, storage, and verification
- Scope-based authorization for endpoint access control
- Key lifecycle management (creation, revocation, rotation, expiration)

## Design

### Security Patterns
- **Bcrypt hashing**: API keys are hashed with bcrypt (work factor 12) before storage
- **SHA-256 prefix lookup**: First 16 chars of SHA-256 hash enable O(1) database lookup before expensive bcrypt verification
- **Secure key generation**: Uses `secrets.token_urlsafe(32)` for 256-bit random keys

### Key Abstractions
- **ApiKey model**: SQLAlchemy model with relationships to User, supporting scopes (JSON), expiration, and usage tracking
- **verify_api_key**: FastAPI dependency that validates X-API-Key header and returns auth context
- **get_current_user**: Dependency that retrieves full User object from auth context
- **require_scope**: Factory function returning scope-checking dependencies

### Architecture
- Dependency injection pattern throughout
- Async/await for all database operations
- Indexes on key_hash, key_prefix, user_id, is_active for query performance

## Flow

```
1. Client Request
       |
       v
2. X-API-Key Header (verify_api_key middleware)
       |
       v
3. SHA-256 prefix computed, DB lookup (O(1) via index)
       |
       v
4. Bcrypt verification against stored hash
       |
       v
5. Check: is_active=True AND not expired
       |
       v
6. Return auth dict: {user_id, scopes, api_key_id}
       |
       v
7. Endpoint gets auth context or full User via dependencies
```

### Key Management Flow
- **Create**: Generate random key -> bcrypt hash -> store with prefix, metadata
- **Revoke**: Set is_active=False (soft delete)
- **Rotate**: Create new key with same settings -> deactivate old key
- **Cleanup**: Periodic task deactivates all expired keys

## Integration

### Dependencies
- `src.database.models`: User model, Base for SQLAlchemy
- `src.database.session`: get_db session dependency

### Exported API
| Function | Purpose |
|----------|---------|
| `verify_api_key` | FastAPI dependency for API key validation |
| `get_current_user` | FastAPI dependency for authenticated User object |
| `require_scope(scope)` | Returns dependency requiring specific scope |
| `create_api_key()` | Create new API key (returns raw key once) |
| `list_user_api_keys()` | List all keys for a user |
| `revoke_api_key()` | Deactivate an API key |
| `rotate_api_key()` | Replace key with new one (same settings) |
| `cleanup_expired_keys()` | Deactivate all expired keys |

### Usage in FastAPI Routes
```python
# Basic auth
@app.get("/data")
async def get_data(user: User = Depends(get_current_user)):
    ...

# Require scope
@app.post("/resource", dependencies=[Depends(require_scope("books:write"))])
async def create_resource(...):
    ...
```

### CLI Tool
`manage_keys.py` provides command-line key management:
- `create <user_id> <name> <scopes> [--days N]`
- `list <user_id>`
- `revoke <key_id>`
- `cleanup`
- `rotate <key_id> [--days N]`

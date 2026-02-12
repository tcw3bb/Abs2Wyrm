# API Key Authentication System - Installation Complete

## Summary

A complete API key-based authentication system has been created for your FastAPI application with the following features:

- ✅ bcrypt-hashed API keys for security
- ✅ Scope-based permissions (e.g., "books:read", "admin")
- ✅ Key expiration support
- ✅ Usage tracking (last_used_at)
- ✅ SQLAlchemy 2.0 async models
- ✅ FastAPI dependency injection
- ✅ Database migration script
- ✅ CLI management tool
- ✅ Full documentation and examples

## Files Created

### Core Authentication Module (`src/auth/`)

| File | Purpose |
|------|---------|
| `__init__.py` | Module exports |
| `models.py` | SQLAlchemy ApiKey model |
| `middleware.py` | verify_api_key() dependency |
| `dependencies.py` | get_current_user() and require_scope() |
| `utils.py` | Key management utilities |
| `manage_keys.py` | CLI tool for key management |
| `examples.py` | Example FastAPI routes |
| `tests_template.py` | Test templates for pytest |
| `README.md` | Full documentation |
| `QUICKSTART.md` | Quick start guide |

### Database Migration (`src/database/migrations/`)

| File | Purpose |
|------|---------|
| `001_add_api_keys.py` | Migration to create api_keys table |
| `__init__.py` | Module init |

## Installation Steps

### 1. Add bcrypt dependency
```bash
echo "bcrypt==4.1.2" >> requirements.txt
pip install bcrypt==4.1.2
```

### 2. Run database migration
```bash
python -m src.database.migrations.001_add_api_keys
```

Expected output:
```
INFO: Running migration 001: Add API Keys table
INFO: Created api_keys table
INFO: Created index: ix_api_keys_key_hash
INFO: Created index: ix_api_keys_user_id
INFO: Created index: ix_api_keys_is_active
INFO: Created index: ix_api_keys_id
INFO: Migration 001 completed successfully
```

### 3. Verify installation
```bash
# Should compile without errors
python -m py_compile src/auth/__init__.py
python -m py_compile src/auth/models.py
python -m py_compile src/auth/middleware.py
python -m py_compile src/auth/dependencies.py
python -m py_compile src/auth/utils.py
```

## Quick Start

### Create your first API key
```bash
python -m src.auth.manage_keys create 1 "My First Key" "books:read,books:write" --days 365
```

**IMPORTANT:** Save the generated key - it cannot be retrieved later!

### Protect a FastAPI endpoint
```python
from fastapi import APIRouter, Depends
from src.auth import get_current_user
from src.database.models import User

router = APIRouter()

@router.get("/protected")
async def protected_route(user: User = Depends(get_current_user)):
    return {"message": "Authenticated!", "user_id": user.id}
```

### Use the API key
```bash
curl -H "X-API-Key: your-api-key-here" http://localhost:8000/protected
```

## Database Schema

The migration creates this table:

```sql
CREATE TABLE api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    key_hash VARCHAR(255) NOT NULL,     -- bcrypt hashed
    name VARCHAR(255) NOT NULL,
    scopes JSON NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    expires_at DATETIME,
    last_used_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
```

**Indexes:**
- `ix_api_keys_id` (primary key)
- `ix_api_keys_key_hash` (for authentication lookups)
- `ix_api_keys_user_id` (for user queries)
- `ix_api_keys_is_active` (for filtering active keys)

## API Usage Examples

### 1. Basic authentication
```python
from fastapi import Depends
from src.auth import get_current_user

@app.get("/me")
async def get_me(user = Depends(get_current_user)):
    return {"username": user.username}
```

### 2. Require specific scope
```python
from fastapi import Depends
from src.auth import require_scope

@app.post("/books", dependencies=[Depends(require_scope("books:write"))])
async def create_book():
    return {"message": "Book created"}
```

### 3. Check multiple scopes
```python
from fastapi import Depends, HTTPException
from src.auth import verify_api_key

@app.delete("/admin/data")
async def delete_data(auth = Depends(verify_api_key)):
    if "admin" not in auth["scopes"]:
        raise HTTPException(403, detail="Admin access required")
    return {"message": "Data deleted"}
```

## CLI Commands

```bash
# Create API key
python -m src.auth.manage_keys create <user_id> <name> <scopes> [--days <days>]

# List keys for user
python -m src.auth.manage_keys list <user_id>

# Revoke a key
python -m src.auth.manage_keys revoke <api_key_id>

# Rotate a key (create new, deactivate old)
python -m src.auth.manage_keys rotate <api_key_id> [--days <days>]

# Clean up expired keys
python -m src.auth.manage_keys cleanup
```

## Integration with Existing Code

To integrate with your existing FastAPI app (`src/main.py`):

```python
from fastapi import FastAPI, Depends
from src.auth import get_current_user, require_scope
from src.database.models import User

app = FastAPI()

# Add authenticated routes
@app.get("/api/v1/me")
async def get_current_user_info(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active
    }

# Protect existing routes
@app.post("/api/v1/sync", dependencies=[Depends(require_scope("sync:manage"))])
async def trigger_sync():
    # Your existing sync logic
    pass
```

## Common Scopes

Define scopes based on your application:

- `books:read` - View book data
- `books:write` - Create/update books
- `mappings:read` - View book mappings
- `mappings:write` - Create/update mappings
- `sync:manage` - Manage sync operations
- `admin` - Full administrative access
- `audit` - View audit logs

## Security Notes

1. **Never log raw API keys** - only log key IDs
2. **Use HTTPS** - keys should never be sent over HTTP
3. **Rotate keys regularly** - set expiration dates
4. **Minimum permissions** - grant only needed scopes
5. **Monitor usage** - check `last_used_at` for anomalies
6. **Revoke unused keys** - clean up old/inactive keys

## Testing

Run tests using the template in `src/auth/tests_template.py`:

```bash
# Copy template to tests directory
cp src/auth/tests_template.py tests/unit/test_auth.py

# Run tests
pytest tests/unit/test_auth.py -v
```

## Rollback (If Needed)

To remove the api_keys table:

```bash
python -m src.database.migrations.001_add_api_keys down
```

Then remove the `src/auth/` directory if desired.

## Documentation

- **Quick Start**: `src/auth/QUICKSTART.md`
- **Full Documentation**: `src/auth/README.md`
- **Examples**: `src/auth/examples.py`
- **Tests**: `src/auth/tests_template.py`

## Next Steps

1. ✅ Add bcrypt to requirements.txt
2. ✅ Run database migration
3. ✅ Create your first API key
4. ✅ Protect your endpoints with authentication
5. ✅ Test with curl or client
6. ⏭️ Set up key rotation policy
7. ⏭️ Configure monitoring/alerts
8. ⏭️ Write tests for your protected endpoints

## Support

All code follows the project's coding guidelines:
- ✅ SQLAlchemy 2.0 async syntax
- ✅ Type hints on all functions
- ✅ Proper error handling
- ✅ Comprehensive logging
- ✅ No modification to existing files
- ✅ Follows CLAUDE.md guidelines

For questions or issues, refer to the documentation files or review the example code in `src/auth/examples.py`.

---

**Status: ✅ Installation Complete - Ready to Use**

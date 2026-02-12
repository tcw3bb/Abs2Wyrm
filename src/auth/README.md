# API Key Authentication System

## Overview

This module provides API key-based authentication for the FastAPI application using bcrypt-hashed keys, scope-based permissions, and session management.

## Installation

Add bcrypt to your requirements.txt:

```bash
echo "bcrypt==4.1.2" >> requirements.txt
pip install bcrypt==4.1.2
```

## Database Setup

Run the migration to create the api_keys table:

```bash
python -m src.database.migrations.001_add_api_keys
```

To rollback:

```bash
python -m src.database.migrations.001_add_api_keys down
```

## Creating API Keys

API keys must be created programmatically. Example:

```python
import bcrypt
import secrets
from datetime import datetime, timedelta
from sqlalchemy import select
from src.auth.models import ApiKey
from src.database.models import User
from src.database.session import get_db

async def create_api_key(user_id: int, name: str, scopes: list[str], days_valid: int = 365):
    """Create a new API key for a user."""
    # Generate random API key
    raw_key = secrets.token_urlsafe(32)

    # Hash with bcrypt
    key_hash = bcrypt.hashpw(raw_key.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    # Calculate expiration
    expires_at = datetime.utcnow() + timedelta(days=days_valid)

    # Save to database
    async with get_db() as session:
        api_key = ApiKey(
            user_id=user_id,
            key_hash=key_hash,
            name=name,
            scopes=scopes,
            is_active=True,
            expires_at=expires_at
        )
        session.add(api_key)
        await session.commit()

    # IMPORTANT: Return raw_key to user - it cannot be recovered later
    return raw_key
```

## Usage Examples

### Protect an endpoint with authentication

```python
from fastapi import Depends
from src.auth import get_current_user
from src.database.models import User

@app.get("/me")
async def get_current_user_info(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active
    }
```

### Require specific scopes

```python
from fastapi import Depends
from src.auth import require_scope

@app.post("/books", dependencies=[Depends(require_scope("books:write"))])
async def create_book(book_data: dict):
    return {"message": "Book created"}

@app.delete("/users/{user_id}", dependencies=[Depends(require_scope("admin"))])
async def delete_user(user_id: int):
    return {"message": "User deleted"}
```

### Access auth context directly

```python
from fastapi import Depends
from src.auth import verify_api_key

@app.get("/check-auth")
async def check_auth(auth: dict = Depends(verify_api_key)):
    return {
        "user_id": auth["user_id"],
        "scopes": auth["scopes"],
        "api_key_id": auth["api_key_id"]
    }
```

## API Key Format

API keys are passed in the `X-API-Key` header:

```bash
curl -H "X-API-Key: your-api-key-here" http://localhost:8000/me
```

## Security Notes

1. **Never log raw API keys** - only log key IDs or user IDs
2. **Keys cannot be recovered** - store them securely when generated
3. **Use HTTPS** - API keys should never be transmitted over plain HTTP
4. **Rotate keys regularly** - set expiration dates and regenerate
5. **Minimum scopes** - grant only the permissions needed
6. **Deactivate not delete** - set is_active=False instead of deleting keys

## Scopes

Common scope patterns:

- `books:read` - Read book data
- `books:write` - Create/update books
- `mappings:read` - Read book mappings
- `mappings:write` - Create/update mappings
- `sync:manage` - Manage sync operations
- `admin` - Full administrative access

## Database Schema

```sql
CREATE TABLE api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    key_hash VARCHAR(255) NOT NULL,
    name VARCHAR(255) NOT NULL,
    scopes JSON NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    expires_at DATETIME,
    last_used_at DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
```

Indexes:
- ix_api_keys_id (primary key)
- ix_api_keys_key_hash (for lookup)
- ix_api_keys_user_id (for user queries)
- ix_api_keys_is_active (for filtering active keys)

## Testing

Test API key creation and validation:

```python
import pytest
from src.auth.models import ApiKey

@pytest.mark.asyncio
async def test_api_key_creation():
    # Test key creation and validation
    pass
```

## Error Responses

- **401 Unauthorized**: Invalid, expired, or missing API key
- **403 Forbidden**: Valid key but insufficient permissions (missing scope)

## Monitoring

The system logs:
- Successful authentications (INFO level)
- Failed authentication attempts (WARNING level)
- Scope violations (WARNING level)
- System errors (ERROR level)

Monitor `last_used_at` field to detect:
- Unused keys (security risk)
- Compromised keys (unusual activity patterns)
- Key lifecycle management needs

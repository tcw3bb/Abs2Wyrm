# API Key Authentication - Quick Start Guide

## Installation

### 1. Add bcrypt to requirements
```bash
echo "bcrypt==4.1.2" >> requirements.txt
pip install bcrypt==4.1.2
```

### 2. Run database migration
```bash
python -m src.database.migrations.001_add_api_keys
```

This creates the `api_keys` table with proper indexes and foreign keys.

## Creating Your First API Key

### Method 1: Using the CLI tool (Recommended)
```bash
# Create an API key for user ID 1 with specific scopes
python -m src.auth.manage_keys create 1 "My First Key" "books:read,books:write" --days 365

# Output:
# ================================================================================
# API KEY CREATED SUCCESSFULLY
# ================================================================================
#
# API Key: abc123xyz789...
# User ID: 1
# Name: My First Key
# Scopes: books:read, books:write
# Valid for: 365 days
#
# WARNING: Save this key now! It cannot be retrieved later.
# ================================================================================
```

**IMPORTANT:** Save the API key immediately - it cannot be retrieved later!

### Method 2: Programmatically
```python
from src.auth import create_api_key
from src.database.session import get_db

async def create_my_key():
    async with get_db() as session:
        raw_key = await create_api_key(
            session=session,
            user_id=1,
            name="Production API Key",
            scopes=["books:read", "books:write", "sync:manage"],
            days_valid=365
        )
        print(f"API Key: {raw_key}")
        # SAVE THIS KEY IMMEDIATELY!

# Run it
import asyncio
asyncio.run(create_my_key())
```

## Using API Keys in Your Application

### Protect a FastAPI endpoint
```python
from fastapi import APIRouter, Depends
from src.auth import get_current_user
from src.database.models import User

router = APIRouter()

@router.get("/protected")
async def protected_route(user: User = Depends(get_current_user)):
    return {
        "message": "You are authenticated!",
        "user_id": user.id,
        "username": user.username
    }
```

### Require specific permissions
```python
from fastapi import Depends
from src.auth import require_scope, get_current_user

@router.post("/books", dependencies=[Depends(require_scope("books:write"))])
async def create_book(user: User = Depends(get_current_user)):
    return {"message": "Book created by user " + user.username}
```

## Making API Requests

### Using curl
```bash
curl -H "X-API-Key: abc123xyz789..." http://localhost:8000/api/v1/me
```

### Using Python requests
```python
import requests

headers = {"X-API-Key": "abc123xyz789..."}
response = requests.get("http://localhost:8000/api/v1/me", headers=headers)
print(response.json())
```

### Using JavaScript fetch
```javascript
fetch('http://localhost:8000/api/v1/me', {
    headers: {
        'X-API-Key': 'abc123xyz789...'
    }
})
.then(response => response.json())
.then(data => console.log(data));
```

## Managing API Keys

### List all keys for a user
```bash
python -m src.auth.manage_keys list 1
```

Output:
```
API Keys for User 1:
====================================================================================================
ID     Name                      Active   Scopes                         Created              Expires
====================================================================================================
1      Production API Key        Yes      books:read, books:write...     2024-01-01 10:00     2025-01-01 10:00
2      Development Key           Yes      books:read                     2024-01-02 11:00     2025-01-02 11:00
3      Old Key                   No       books:read, books:write        2023-01-01 09:00     2024-01-01 09:00 (EXPIRED)
====================================================================================================
```

### Revoke a key
```bash
python -m src.auth.manage_keys revoke 2
```

### Rotate a key (create new, deactivate old)
```bash
python -m src.auth.manage_keys rotate 1 --days 365
```

### Clean up expired keys
```bash
python -m src.auth.manage_keys cleanup
```

## Common Scopes

Define scopes based on your application needs:

| Scope | Description |
|-------|-------------|
| `books:read` | View book data |
| `books:write` | Create and update books |
| `mappings:read` | View book mappings |
| `mappings:write` | Create and update mappings |
| `sync:manage` | Manage sync operations |
| `admin` | Full administrative access |
| `audit` | View audit logs |

## Security Best Practices

1. **Use HTTPS** - Never send API keys over HTTP
2. **Rotate regularly** - Set expiration dates (30-365 days)
3. **Minimum permissions** - Grant only needed scopes
4. **Monitor usage** - Check `last_used_at` for unusual activity
5. **Revoke unused keys** - Clean up old/unused keys
6. **Never commit keys** - Add to .gitignore, use .env files
7. **Log security events** - Monitor authentication failures

## Error Handling

### 401 Unauthorized
API key is invalid, expired, or missing:
```json
{
    "detail": "Invalid API key"
}
```

**Fix:** Check the key is correct and hasn't expired.

### 403 Forbidden
Valid key but missing required permission:
```json
{
    "detail": "Insufficient permissions: 'admin' scope required"
}
```

**Fix:** Create a new key with the required scope or add scope to existing key.

## Testing

Test your authentication in development:

```python
import pytest
from src.auth import verify_api_key

@pytest.mark.asyncio
async def test_my_endpoint(db_session, test_api_key):
    auth = await verify_api_key(
        x_api_key=test_api_key["raw_key"],
        session=db_session
    )
    assert auth["user_id"] == 1
```

See `src/auth/tests_template.py` for complete test examples.

## Troubleshooting

### "API key required" error
- Make sure you're sending the `X-API-Key` header
- Check header name is exact (case-sensitive)

### "Invalid API key" error
- Verify the key hasn't been revoked
- Check you copied the entire key (no truncation)
- Ensure key belongs to correct environment

### "API key expired" error
- Create a new key or rotate the expired one
- Set longer expiration when creating keys

### "Insufficient permissions" error
- Check which scopes your endpoint requires
- Create new key with correct scopes

## Advanced Usage

### Custom scope validation
```python
from fastapi import Depends, HTTPException
from src.auth import verify_api_key

@router.post("/special")
async def special_operation(auth: dict = Depends(verify_api_key)):
    # Require EITHER admin OR special:access scope
    scopes = auth["scopes"]
    if "admin" not in scopes and "special:access" not in scopes:
        raise HTTPException(403, detail="Requires admin or special:access scope")

    return {"message": "Access granted"}
```

### Scheduled key rotation
```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from src.auth import cleanup_expired_keys
from src.database.session import get_db

scheduler = AsyncIOScheduler()

@scheduler.scheduled_job('cron', hour=0)  # Run daily at midnight
async def daily_cleanup():
    async with get_db() as session:
        count = await cleanup_expired_keys(session)
        print(f"Deactivated {count} expired keys")

scheduler.start()
```

## Next Steps

1. Review the full documentation in `README.md`
2. Check example routes in `examples.py`
3. Set up monitoring for key usage
4. Implement key rotation policy
5. Configure rate limiting per key

## Support

- View detailed API: `src/auth/README.md`
- Example routes: `src/auth/examples.py`
- Test templates: `src/auth/tests_template.py`
- Database migration: `src/database/migrations/001_add_api_keys.py`

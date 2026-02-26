# Multi-User Database Design

Design for multi-user from day one to avoid migration pain.

## Core Tables

### users table
- Stores user credentials (encrypted)
- Authentication information
- Sync preferences per user

### book_mappings table
- All mappings include `user_id` foreign key
- UNIQUE constraints: `(user_id, abs_library_item_id)`
- Foreign key cascade: `ON DELETE CASCADE`

## Benefits

- Avoids painful migration later
- Each user has separate sync settings
- User data properly isolated
- Scales to household/small team use

## SQLAlchemy 2.0 Patterns

```python
# WRONG - SQLAlchemy 1.x query() syntax (deprecated)
session = Session()
result = await session.query(User).filter_by(username="alice").first()
users = await session.query(User).filter(User.is_active == True).all()

# CORRECT - SQLAlchemy 2.0 select() syntax
from sqlalchemy import select

async with get_db() as session:
    # Single record
    stmt = select(User).where(User.username == "alice")
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    # Multiple records with boolean comparison
    stmt = select(User).where(User.is_active.is_(True))
    result = await session.execute(stmt)
    users = result.scalars().all()

    # Efficient lookup with indexed column (e.g., API key prefix)
    from src.auth.utils import compute_key_prefix
    key_prefix = compute_key_prefix(raw_key)
    stmt = select(ApiKey).where(
        ApiKey.key_prefix == key_prefix,
        ApiKey.is_active.is_(True)
    )
    result = await session.execute(stmt)
    api_key = result.scalar_one_or_none()
```

## Key Patterns

- Use `select(Model).where(conditions)` instead of `session.query(Model).filter()`
- Use `.is_(True)` / `.is_(False)` for boolean comparisons (not `== True`)
- Use `.scalar_one_or_none()` for single results, `.scalars().all()` for multiple
- Always use async context managers: `async with get_db() as session:`

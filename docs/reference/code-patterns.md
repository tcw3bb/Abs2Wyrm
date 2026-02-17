# Code Patterns

Reusable patterns for common tasks in the audiobook-storygraph project.

---

## Encryption Pattern (Fernet)

```python
from cryptography.fernet import Fernet

# Generate key (store in environment)
encryption_key = Fernet.generate_key()

# Encrypt
fernet = Fernet(encryption_key)
encrypted = fernet.encrypt(plaintext.encode())

# Decrypt
decrypted = fernet.decrypt(encrypted).decode()
```

**Use for**: passwords, session cookies, API tokens

---

## Retry Pattern with Exponential Backoff

```python
async def retry_async(
    func: Callable,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    backoff_exponent: float = 2.0
):
    for attempt in range(max_attempts):
        try:
            return await func()
        except Exception as e:
            if attempt < max_attempts - 1:
                delay = base_delay * (backoff_exponent ** attempt)
                await asyncio.sleep(delay)
            else:
                raise
```

---

## Rate Limiting Pattern (Token Bucket)

```python
class RateLimiter:
    def __init__(self, capacity: int, refill_rate: float):
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate
        self.last_refill = time.time()

    async def acquire(self):
        # Refill tokens
        now = time.time()
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

        # Wait if no tokens available
        if self.tokens < 1:
            wait_time = (1 - self.tokens) / self.refill_rate
            await asyncio.sleep(wait_time)
            self.tokens = 0
        else:
            self.tokens -= 1
```

---

## Session Management Pattern

```python
class BookWyrmSession:
    async def login(self):
        # Get CSRF token
        login_page = await self.session.get(f"{self.base_url}/login")
        csrf = self.session.cookies.get('csrftoken')

        # Login
        await self.session.post(f"{self.base_url}/login", data={
            'username': self.username,
            'password': self.decrypt_password(),
            'csrfmiddlewaretoken': csrf
        })

        # Store encrypted session
        encrypted_session = self.encrypt_session(self.session.cookies)
        await self.save_to_db(encrypted_session)

    async def refresh_if_needed(self):
        if not await self.is_authenticated():
            await self.login()
```

---

## SQLAlchemy 2.0 Query Patterns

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

**Key Patterns**:
- Use `select(Model).where(conditions)` instead of `session.query(Model).filter()`
- Use `.is_(True)` / `.is_(False)` for boolean comparisons (not `== True`)
- Use `.scalar_one_or_none()` for single results, `.scalars().all()` for multiple
- Always use async context managers: `async with get_db() as session:`

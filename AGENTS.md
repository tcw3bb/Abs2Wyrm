# AGENTS.md - Coding Guidelines

## Build / Lint / Test Commands

### Environment Setup
```bash
# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Running Tests
```bash
# Run all tests
pytest

# Run single test file
pytest tests/unit/test_audiobookshelf_client.py

# Run specific test function
pytest tests/unit/test_book_matcher.py::test_match_by_isbn -v

# Run with coverage
pytest --cov=src --cov-report=html

# Run integration tests (requires running services)
pytest tests/integration -v

# Run e2e tests (requires ABS + BookWyrm)
pytest tests/e2e -v --e2e
```

### Linting & Formatting
```bash
# Format code
black src/ tests/

# Check type hints
mypy src/

# Lint with flake8
flake8 src/ tests/

# Check for dead code with vulture
vulture src/ .vulture_whitelist.py --min-confidence 80

# Run all checks
black --check src/ tests/ && mypy src/ && flake8 src/ tests/ && vulture src/ .vulture_whitelist.py --min-confidence 80 && pytest
```

### Pre-commit Hooks
```bash
# Install pre-commit hooks (one-time setup)
pre-commit install

# Run manually on all files
pre-commit run --all-files

# Hooks run automatically on git commit
# Includes: black, isort, flake8, mypy, vulture, trailing whitespace, private key detection
```

### Calling AI Subagents

This project supports spawning AI subagents for parallel development using OpenCode CLI with MiniMax M2.1 models.

**Available Models:**

1. **Chutes MiniMax M2.1 TEE** (2 instances available)
   - Model: `chutes/MiniMaxAI/MiniMax-M2.1-TEE`
   - Fast, reliable, good for code generation

2. **NanoGPT MiniMax M2.1** (2 instances available)
   - Model: `nano-gpt/minimax/minimax-m2.1`
   - Alternative provider, same model family

**⚠️ IMPORTANT: Permission Model**

OpenCode agents require **interactive approval** for bash commands and file operations. There are two approaches:

**Approach 1: Interactive Mode (Recommended for single agent)**
```bash
# Agent runs interactively and prompts for approval
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Your prompt here"
```

**Approach 2: Piped Input with Echo (Non-interactive, limited)**
```bash
# Agent runs non-interactively but CANNOT execute bash/write files without approval
echo "Your prompt here" | opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE
```

**Approach 3: Custom Agents with Pre-approved Permissions (Advanced)**
```bash
# Create a custom agent with bash permissions pre-approved
cd ~/code/audiobook-storygraph
opencode agent create \
  --path ./.claude/agents/sync-worker.md \
  --description "Sync service worker with auto-approved tools" \
  --mode subagent \
  --tools "bash,read,write,edit,glob" \
  --model chutes/MiniMaxAI/MiniMax-M2.1-TEE

# Use the custom agent
opencode run --agent sync-worker "Your prompt here"
```

**🚫 DOES NOT WORK: Background Execution**
```bash
# ❌ This FAILS - agent cannot prompt for approval in background
nohup opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Task" > log.txt 2>&1 &
```

**✅ RECOMMENDED STRATEGY FOR THIS PROJECT:**

Since true parallel execution with full permissions isn't supported, use **sequential execution** with interactive agents OR have the primary agent (you) coordinate and delegate work using the Task tool.

**Sequential Execution:**
```bash
# Agent 1: Security Audit
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Run security audit on src/auth/ and src/database/encryption.py. Check for: SQL injection, authentication bypasses, timing attacks, weak crypto. Apply .claude/rules security standards."

# Agent 2: Database Migrations (after Agent 1 completes)
opencode run -m chutes/MiniMaxAI/MiniMax-M2.1-TEE "Create and test database migration for adding indexes to user_id foreign keys. Apply migration and verify with pytest tests/integration/test_database.py"

# Agent 3: API Client Tests
opencode run -m nano-gpt/minimax/minimax-m2.1 "Write unit tests for src/audiobookshelf/client.py covering authentication, error handling, and rate limiting. Use pytest-asyncio and aim for 90%+ coverage."

# Agent 4: Documentation Updates (can run parallel with Agent 3 if coordinated)
opencode run -m nano-gpt/minimax/minimax-m2.1 "Update API documentation in docs/api/ based on current FastAPI endpoints in src/api/. Include authentication examples and error responses."
```

**Best Practices:**

- ✅ Use interactive mode for agents that need to execute commands
- ✅ Assign non-overlapping file scopes to avoid conflicts
- ✅ Use Task tool in primary agent to spawn subagents (built-in OpenCode feature)
- ✅ Include full context in each prompt (agents don't share state)
- ✅ Test agent commands manually first before automation
- ❌ Don't use background execution (`&` and `nohup`) - permission prompts fail
- ❌ Don't assign same files to multiple agents (causes merge conflicts)
- ❌ Don't expect agents to auto-approve dangerous operations (rm, git push, etc.)

## Implementation Guides

Guide should be specific for another AI to do, with prompts, and spawning subagents to speed up work and not conflict with the same files. when calling for subagents, just include in the prompt to call subagents, no fancy claude way of call subagesnt with json or anything like that. Also the prompts should include to keep great code logic, simpleastic and coded securily. also in the guide testing should be included to make sure its working as exspected. Make sure to include updating the MASTER_TODO.md in the Guides never delete items from the MASTER_TODO.md.


### Running the Service
```bash
# Development with hot reload
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000

# Production
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4

# Docker
docker-compose up -d
docker-compose logs -f sync-service
```

## Code Style Guidelines

### Imports
- Import order: stdlib → third-party → local
- Use absolute imports for local modules (e.g., `from src.bookwyrm.client import BookWyrmClient`)
- Group imports with blank lines between sections
- Avoid wildcard imports (`from module import *`)
- Use `isort` to organize imports automatically

### Formatting
- Use **Black** (line length 88)
- Use **isort** for import organization
- 4 spaces for indentation (no tabs)
- Two blank lines before top-level functions/classes
- One blank line before methods within classes

### Type Hints
- **Required** for all function signatures
- Use Python 3.11+ syntax (`dict[str, int]` instead of `Dict[str, int]`)
- Prefer `T | None` for optional types in Python 3.11+ (use `Optional[T]` for Python 3.9/3.10 compatibility if needed)
- Use `TypedDict`, `dataclass`, or Pydantic models for complex data structures
- Return `None` explicitly for functions without return value
- Use `await` correctly in async functions (await all coroutine calls)

### Naming Conventions
- **Variables/functions**: `snake_case` (e.g., `user_id`, `sync_progress()`)
- **Classes**: `PascalCase` (e.g., `AudiobookshelfClient`, `BookMapping`)
- **Constants**: `UPPER_SNAKE_CASE` (e.g., `PAUSE_DETECTION_MINUTES`)
- **Private methods**: `_leading_underscore` (e.g., `_login()`)
- **Database tables**: `snake_case` (e.g., `book_mappings`)
- **API endpoints**: `kebab-case` for URLs, `snake_case` for parameters

### Error Handling
- **Never** use bare `except:` - specify exception types
- Create custom exception classes in `exceptions.py` files
- Use context managers (`async with`, `with`) for resources
- Log errors with context (what, where, why)
- Wrap external API calls with retry logic (see `retry_async()`)
- Return meaningful error messages to clients (400/401/500)
- Use `raise from` to preserve exception chains: `raise ValueError("message") from original_exc`

### Asynchronous Code
- Use `async`/`await` consistently (no `asyncio.run()` in library code)
- Prefer `aiohttp` over `requests` for HTTP calls
- Use `asyncio.create_task()` for concurrent fire-and-forget calls
- Cancel tasks appropriately in cleanup/shutdown
- Don't block async code with synchronous I/O

### Database
- Use SQLAlchemy 2.0 ORM (no raw SQL unless necessary)
- Use context managers for sessions: `async with get_db() as session:`
- Query with `select()` syntax: `stmt = select(Model).where(Model.field == value)` then `await session.execute(stmt)`
- Use `.is_(True)` or `.is_(False)` for boolean comparisons, not `== True`
- Commit after each transaction, don't leave transactions open
- Use indexes on foreign keys and query fields (especially for lookups like `user_id`, `key_prefix`)
- Use Pydantic schemas for request/response validation
- See `.claude/rules/rules/languages/python/CLAUDE.md` for security best practices

### FastAPI Specific
- Use dependency injection for config, database, clients
- Define Pydantic models in `src/schemas/`
- Use `path="path/to/endpoint"` (relative, no leading `/`)
- Status codes: 200 OK, 201 Created, 204 No Content, 400 Bad Request, 401 Unauthorized, 404 Not Found, 500 Internal Server Error
- Return JSON responses (no plain text)

### Logging
- Use standard `logging` module (not `print()`)
- Log levels: DEBUG (dev detail), INFO (normal ops), WARNING (recoverable issues), ERROR (failures), CRITICAL (service down)
- Include context: `"Action failed: {error}"` not `"Error: {error}"`
- Log to console AND file (see `utils/logger.py`)

### Security
- **Never commit secrets**: `.env`, keys, tokens, passwords
- Use environment variables for all sensitive data
- Validate all inputs (Pydantic schemas help) with max length constraints
- Sanitize URLs and file paths (use `src/utils/path_validator.py` and `src/utils/ssrf_protection.py`)
- Use HTTPS for all external calls (except localhost)
- Don't log sensitive data (credentials, user IDs in prod)
- Encrypt passwords and session cookies with Fernet before storing in database
- **Authentication**: Use bcrypt with minimum 12 rounds for password hashing
- **Token generation**: Use `secrets` module, not `random` (see `secrets.token_urlsafe()`)
- **API key storage**: Hash with bcrypt, store SHA-256 prefix for O(1) indexed lookup
- **Performance**: Cache expensive operations like encryption key retrieval with `@lru_cache`
- **Reference**: See `.claude/rules/rules/languages/python/CLAUDE.md` for comprehensive security guidelines

### Testing
- Write `async def test_*()` for async code using `pytest-asyncio`
- Mock external dependencies (ABS, BookWyrm) in unit tests
- Use fixtures (`src/conftest.py` or `tests/conftest.py`) for common setup
- Test error cases (not just happy paths)
- Aim for 80%+ code coverage
- Integration tests should avoid running indefinitely

### Comments
- Prefer self-documenting code over comments
- Use docstrings for functions/classes（Google style）
- Comments should explain "why" not "what"
- No comment-out code (delete it, git has history)

### Project Structure
- Keep files under 300 lines (split if larger)
- Keep functions under 50 lines (split if larger)
- One logical purpose per module
- Use `__init__.py` to expose public API
- Put configuration in `src/config/` directory (environment-based settings)
- Put data models in `src/database/models.py` (or split by domain: `src/auth/models.py`)
- Put API schemas in `src/schemas/` (Pydantic models for validation)
- Put utilities in `src/utils/` (validators, sanitizers, helpers)
- Put middleware in `src/middleware/` (security headers, rate limiting)

### Docker
- Use multi-stage builds for production
- Run as non-privileged user
- Add health checks to containers
- Mount volumes for persistent data
- Use `.dockerignore` (exclude `.venv`, `.git`, `__pycache__`)

### Git Workflow
- Feature branches: `feature/checkout-progress`
- Commit messages: conventional commits (`feat: add pause detection`, `fix: handle connection timeout`)
- Pull requests required for main branch
- Run checks before pushing: `black --check && mypy && pytest`

---

## Research Insights

### BookWyrm Authentication: Critical Understanding
**BookWyrm uses TWO different authentication methods**:
1. **User Actions** (what we're implementing): Session-based authentication with cookies + CSRF tokens
2. **Federation** (server-to-server): ActivityPub with HTTP signatures

**CRITICAL**: We are NOT implementing a federated server. We are acting as a USER.

**Correct Implementation**:
```python
# Step 1: GET /login to get CSRF token
response = session.get('https://bookwyrm.example.com/login')
csrf_token = session.cookies.get('csrftoken')

# Step 2: POST login with credentials
session.post('/login', data={
    'username': username,
    'password': password,
    'csrfmiddlewaretoken': csrf_token
})

# Step 3: All subsequent requests use session + CSRF
session.post('/reading-status/start', data={
    'book': book_id,
    'csrfmiddlewaretoken': session.cookies.get('csrftoken')
})
```

**All BookWyrm POST requests require**:
- Valid session cookie (from login)
- CSRF token in request data
- Form-encoded data (not JSON)

### BookWyrm Anubis DDoS Protection Bypass
**CRITICAL**: BookWyrm instances (like bookwyrm.social) use Anubis proof-of-work DDoS protection that blocks automated access.

**Two-Stage Bypass Strategy** (implemented in `src/bookwyrm/anubis_solver.py` and `src/bookwyrm/anubis_playwright.py`):

1. **Stage 1: HTTP-Based Solver (Fast, but may fail)**
   - Extract challenge from HTML: `<script id="anubis_challenge" type="application/json">`
   - Solve SHA256 proof-of-work: Find nonce where `SHA256(randomData + nonce)` has N leading zero nibbles
   - Submit solution via GET to `/.within.website/x/cmd/anubis/api/pass-challenge`
   - **Issue**: Sometimes gets 403 Forbidden (solution rejected or challenge expired)

2. **Stage 2: Playwright Browser Automation (Fallback, reliable)**
   - Launch headless Chromium with Playwright
   - Navigate to login page and wait for browser's JavaScript to solve Anubis naturally
   - Extract session cookies after bypass completes
   - Transfer cookies to main HTTP session
   - **Advantage**: 100% success rate, works like a real browser

**Setup Requirements**:
```bash
# Install Playwright (already in requirements.txt)
pip install playwright==1.49.0

# Install browser binaries (required for Docker)
playwright install chromium

# For Docker: Add to Dockerfile after pip install
RUN playwright install --with-deps chromium
```

**How It Works in Production**:
```python
# In src/bookwyrm/session.py login()
anubis_solved = await AnubisSession.solve_and_authenticate(session, login_url)

if not anubis_solved:
    # HTTP solver failed, use Playwright fallback
    cookies = await bypass_anubis_with_playwright(login_url, username, password)
    session.cookie_jar.update_cookies(cookies)
```

**Key Files**:
- `src/bookwyrm/anubis_solver.py` - HTTP-based SHA256 proof-of-work solver
- `src/bookwyrm/anubis_playwright.py` - Browser automation fallback
- `test_playwright_anubis.py` - Test script to verify Playwright bypass works

**Docker Notes**:
- Playwright requires system dependencies (installed via `--with-deps`)
- Adds ~500MB to Docker image (Chromium browser)
- Worth it for 100% reliable BookWyrm login

### Audiobookshelf WebSocket Events
- Use Socket.IO, not raw WebSocket
- Authenticate with JWT token in `auth` parameter
- Key event: `user_media_progress_updated`
- Progress data includes: `libraryItemId`, `progress` (0.0-1.0), `currentTime`, `duration`, `isFinished`
- No explicit "stopped listening" event - must infer from inactivity

### Multi-User Database Design
Design for multi-user from day one to avoid migration pain:
- `users` table with encrypted credentials
- All mappings include `user_id` foreign key
- UNIQUE constraints: `(user_id, abs_library_item_id)`
- Foreign key cascade: `ON DELETE CASCADE`

---

## Code Patterns

### Encryption Pattern (Fernet)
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

### Retry Pattern with Exponential Backoff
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

### Rate Limiting Pattern (Token Bucket)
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

### Session Management Pattern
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

## Pain Points & Gotchas

### BookWyrm CSRF Token Handling
- CSRF token is in cookies as `csrftoken`
- Must be included in POST data as `csrfmiddlewaretoken` (note the "token" suffix)
- Token can expire - always get fresh token before POST
- Django may also require `X-CSRFToken` header in some cases

### Session Expiration Detection
- BookWyrm sessions expire after inactivity
- Returns 401 or redirects to /login when expired
- Must detect expiration and re-login automatically
- Store session expiry time in database

### Pause Detection Strategy
Multiple triggers needed (not just timeout):
- **Inactivity**: 2 minutes (configurable)
- **Progress delta**: Sync every 5% change
- **Explicit pause**: If ABS sends pause event
- **Completion**: Always sync when `isFinished=true`
- **Minimum interval**: Never sync more than once per 60 seconds

### Book Matching False Positives
70% confidence causes wrong matches. Use tiered approach:
- **95%+**: Auto-add (ISBN/ASIN exact match)
- **90-94%**: Auto-add with logging (high fuzzy match)
- **80-89%**: Flag for manual review (medium confidence)
- **<80%**: Skip with warning (too low)

### SQLAlchemy 2.0 Patterns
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

---

## Dependencies & Integrations

### Core Dependencies
- **fastapi** (0.104+): Web framework with async support
- **uvicorn** (0.24+): ASGI server
- **sqlalchemy** (2.0+): ORM with async support
- **aiohttp** (3.9+): Async HTTP client for BookWyrm
- **python-socketio** (5.10+): Socket.IO client for ABS
- **pydantic** (2.5+): Data validation
- **cryptography** (41.0+): Fernet encryption for secrets

### Dev Dependencies
- **pytest** + **pytest-asyncio**: Testing
- **pytest-cov**: Coverage reporting
- **black**: Code formatting
- **mypy**: Type checking
- **flake8**: Linting

### External Services
- **Audiobookshelf**: WebSocket (Socket.IO) + REST API
- **BookWyrm**: Session-based HTTP + Django forms
- **ntfy** (optional): Push notifications
- **Prometheus** (optional): Metrics collection

---

## Configuration Notes

### Environment Variables
```bash
# Audiobookshelf
ABS_URL=http://audiobookshelf:8080

# BookWyrm
BOOKWYRM_DOMAIN=bookwyrm.example.com

# Encryption (generate with Fernet.generate_key())
ENCRYPTION_KEY=<base64-encoded-key>

# Sync Settings
AUTO_ADD_BOOKS=true
PAUSE_DETECTION_MINUTES=2
MIN_PROGRESS_CHANGE=5

# Monitoring
NTFY_URL=https://ntfy.sh/your-topic
ENABLE_WEBHOOKS=true
WEBHOOK_URL=https://your-server.com/webhook

# Logging
LOG_LEVEL=INFO
LOG_PATH=/data/logs/sync.log
```

### Generate Encryption Key
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Database Path
Default: `/data/sync.db` (in Docker)  
Development: `./data/sync.db`

---

## Ideas & Decisions

### Parallel AI Agent Implementation
Implementation designed for 3+ AI agents working simultaneously:
- Each phase divided into parallel tasks
- Agents assigned specific files to avoid conflicts
- Integration agent combines work after each phase
- MASTER_TODO.md tracks all progress (never delete items)

### Multi-User Support from Day One
Database schema supports multiple users from start:
- Avoids painful migration later
- Each user has separate sync settings
- User data properly isolated
- Scales to household/small team use

### Defense-in-Depth Security
Multiple layers of security:
1. Encryption at rest (Fernet for passwords/sessions)
2. Input validation (Pydantic schemas)
3. Rate limiting (prevent abuse)
4. CSRF protection (all BookWyrm POST requests)
5. Session management (auto-refresh, timeout detection)
6. No secrets in git (.env excluded)

### Monitoring Strategy
Three complementary approaches:
1. **ntfy**: Immediate alerts (errors, completions)
2. **Webhooks**: Custom integrations (automation)
3. **Prometheus**: Trends and dashboards (observability)

### Manual Mapping Escape Hatch
Not all books will auto-match - provide manual override:
- API endpoints for creating/updating mappings
- List unmatched books
- Search suggestions from BookWyrm
- Simple web UI for management

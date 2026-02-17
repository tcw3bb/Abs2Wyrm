# AGENTS.md - Coding Guidelines

## NEVER EVER DO
These rules are ABSOLUTE:

## Testing
- Always test the code before making edits
- After a fix is implemented put the issue and the fix into TROUBLESHOOT.md at root project folder include Symptom, Root Cause, Solution, Status

### NEVER Publish Sensitive Data
- NEVER publish passwords, API keys, tokens to git/npm/docker
- Before ANY commit: verify no secrets included

### NEVER Commit .env Files
- NEVER commit `.env` to git
- ALWAYS verify `.env` is in `.gitignore`

### NEVER Hardcode Credentials
- ALWAYS use environment variables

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

**See [AI Subagent Strategy](docs/reference/ai-subagent-strategy.md) for detailed guide on:**
- Available models and configurations
- Permission models and approval workflows
- Sequential vs parallel execution strategies
- Best practices for spawning subagents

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

## Reference Documentation

For detailed information, see:
- **[Code Patterns](docs/reference/code-patterns.md)** - Encryption, retry logic, rate limiting, session management
- **[Pain Points & Gotchas](docs/reference/pain-points-gotchas.md)** - BookWyrm auth, SQLAlchemy 2.0, pause detection strategies
- **[Dependencies & Integrations](docs/reference/dependencies-integrations.md)** - Package versions, external services
- **[Configuration Notes](docs/reference/configuration-notes.md)** - Environment variables, database setup, architectural decisions
- **[BookWyrm Anubis Bypass](docs/reference/bookwyrm-anubis-bypass.md)** - DDoS protection workarounds
- **[AI Subagent Strategy](docs/reference/ai-subagent-strategy.md)** - Parallel AI agent workflows

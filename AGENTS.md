# AGENTS.md - Coding Guidelines

## NEVER EVER DO
- NEVER publish passwords, API keys, tokens to git/npm/docker
- NEVER commit `.env` to git (ALWAYS verify `.env` is in `.gitignore`)
- NEVER hardcode credentials (ALWAYS use environment variables)
- NEVER use bare `except:` - specify exception types
- Before ANY commit: verify no secrets included

## Testing
- Always test code before making edits
- After a fix: document in TROUBLESHOOT.md (Symptom, Root Cause, Solution, Status)

## Build / Lint / Test Commands

### Environment Setup
```bash
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### Tests
```bash
pytest                                      # All tests
pytest tests/unit/test_file.py             # Single file
pytest tests/unit/test_file.py::test_name  # Specific test
pytest --cov=src --cov-report=html         # With coverage
```

### Linting
```bash
black src/ tests/ && mypy src/ && flake8 src/ tests/ && vulture src/ .vulture_whitelist.py --min-confidence 80 && pytest
```

### Pre-commit
```bash
pre-commit install       # One-time setup
pre-commit run --all-files
```

### Run Service
```bash
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000  # Dev
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4  # Prod
docker-compose up -d && docker-compose logs -f sync-service  # Docker
```

## Implementation Guides
Guides for AI agents:
- Assign different files to prevent conflicts
- Include testing verification steps
- Keep code simple, secure, well-documented
- Update MASTER_TODO.md (never delete items)

See [AI Subagent Strategy](docs/reference/ai-subagent-strategy.md) for spawning subagents.

## Code Style Guidelines

### Python Essentials
- **Imports**: stdlib → third-party → local (use `isort`)
- **Format**: Black (line length 88), 4 spaces
- **Type hints**: Required for all functions, use Python 3.11+ syntax
- **Naming**: `snake_case` (vars/funcs), `PascalCase` (classes), `UPPER_SNAKE_CASE` (constants)
- **Async**: Use `async`/`await`, prefer `aiohttp` over `requests`

### SQLAlchemy 2.0
```python
# Use select() syntax, not query()
async with get_db() as session:
    stmt = select(User).where(User.is_active.is_(True))
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
```

### Security (CRITICAL)
- **Never commit secrets**: `.env`, keys, tokens, passwords
- Validate all inputs with Pydantic schemas (max length constraints)
- Sanitize URLs/paths (use `src/utils/path_validator.py`, `ssrf_protection.py`)
- Use HTTPS for external calls (except localhost)
- Encrypt passwords/sessions with Fernet before DB storage
- **Auth**: bcrypt minimum 12 rounds for password hashing
- **Tokens**: Use `secrets` module, not `random`
- **API keys**: Hash with bcrypt, store SHA-256 prefix for O(1) lookup
- See `.claude/rules/rules/languages/python/CLAUDE.md` for comprehensive guidelines

### Project Structure
- Files < 300 lines, functions < 50 lines
- `src/config/` - settings, `src/database/models.py` - data models
- `src/schemas/` - Pydantic models, `src/utils/` - helpers
- `src/middleware/` - security headers, rate limiting

### FastAPI
- Use dependency injection for config/database/clients
- Status codes: 200/201/204/400/401/404/500
- Return JSON responses (no plain text)

### Git Workflow
- Feature branches: `feature/name`
- Conventional commits: `feat:`, `fix:`, `refactor:`
- Run checks before push: `black --check && mypy && pytest`

## Reference Documentation

See [docs/reference/](docs/reference/) for detailed guides:
- [AI Subagent Strategy](docs/reference/ai-subagent-strategy.md) - Parallel AI workflows
- [BookWyrm Anubis Bypass](docs/reference/bookwyrm-anubis-bypass.md) - DDoS protection workarounds
- [BookWyrm Authentication](docs/reference/bookwyrm-authentication.md) - Session + CSRF patterns
- [Audiobookshelf WebSocket](docs/reference/audiobookshelf-websocket.md) - Socket.IO events
- [Code Patterns](docs/reference/code-patterns.md) - Encryption, retry, rate limiting
- [Database Design](docs/reference/database-design.md) - Multi-user, SQLAlchemy 2.0
- [Book Matching](docs/reference/book-matching.md) - Confidence thresholds
- [Pain Points & Gotchas](docs/reference/pain-points-gotchas.md) - Common issues
- [Dependencies & Integrations](docs/reference/dependencies-integrations.md) - Package versions
- [Configuration Notes](docs/reference/configuration-notes.md) - Environment variables

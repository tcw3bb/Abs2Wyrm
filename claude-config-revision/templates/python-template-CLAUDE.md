# Python Project Template - CLAUDE.md

Project-specific configuration for Python applications.

---

## Framework Requirements

### Python Structure
- **Python version**: 3.11+ (specified in `.python-version`)
- **Package manager**: pip with `pyproject.toml`
- **Project layout**: `src/` layout for clean imports
- **Dependencies**: `requirements.txt` + `requirements-dev.txt`

### Directory Structure
```
src/
├── __init__.py
├── main.py          # Application entry point
├── config/          # Configuration management
├── database/        # Database models and migrations
├── api/             # API endpoints (if FastAPI)
├── services/        # Business logic
└── utils/           # Utility functions

tests/
├── unit/            # Unit tests
├── integration/     # Integration tests
└── e2e/             # End-to-end tests
```

---

## Build Commands

```bash
# Setup environment
python3.11 -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Run application
python -m src.main

# FastAPI with hot reload
uvicorn src.main:app --reload
```

---

## Testing Commands

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/unit/test_example.py

# Run with coverage
pytest --cov=src --cov-report=html

# Run integration tests only
pytest tests/integration -v

# Run with markers
pytest -m "not slow"
```

---

## Linting & Formatting

```bash
# Format code (required before commit)
black src/ tests/

# Sort imports
isort src/ tests/

# Type checking
mypy src/

# Linting
flake8 src/ tests/

# Check for dead code
vulture src/ --min-confidence 80

# Run all checks
black --check src/ tests/ && \
isort --check src/ tests/ && \
mypy src/ && \
flake8 src/ tests/ && \
pytest
```

---

## Quality Gates

### Before Commit
- black formatting applied: `black src/ tests/`
- isort applied: `isort src/ tests/`
- mypy passes: `mypy src/`
- flake8 passes: `flake8 src/ tests/`
- All tests pass: `pytest`
- Coverage > 80%: `pytest --cov=src`

### Code Standards
- Files: Max 300 lines (split if larger)
- Functions: Max 50 lines (refactor if larger)
- Type hints required for all function signatures
- Docstrings required for public functions (Google style)

---

## Required Dependencies

```txt
# requirements.txt
fastapi==0.104.0
uvicorn[standard]==0.24.0
sqlalchemy==2.0.23
pydantic==2.5.0
python-dotenv==1.0.0
```

```txt
# requirements-dev.txt
pytest==7.4.3
pytest-asyncio==0.21.1
pytest-cov==4.1.0
black==23.12.1
isort==5.13.2
mypy==1.7.1
flake8==6.1.0
vulture==2.10
```

---

## Environment Variables

```bash
# .env.example
DATABASE_URL=postgresql://user:pass@localhost:5432/db
LOG_LEVEL=INFO
SECRET_KEY=your-secret-key-here
API_HOST=0.0.0.0
API_PORT=8000
```

**IMPORTANT**:
- Never commit `.env`
- Use `python-dotenv` to load variables
- Validate all env vars at startup

---

## Security Requirements

- Use `secrets` module for token generation (not `random`)
- Parameterized queries only (SQLAlchemy ORM preferred)
- Hash passwords with bcrypt (min 12 rounds)
- Validate all inputs with Pydantic schemas
- Escape outputs to prevent injection
- Use HTTPS in production
- Implement rate limiting

---

## Type Hints

Required for all functions:

```python
# Good
def process_data(items: list[dict[str, Any]]) -> dict[str, int]:
    """Process items and return summary."""
    return {"count": len(items)}

# Bad (no type hints)
def process_data(items):
    return {"count": len(items)}
```

Use Python 3.11+ syntax:
- `list[str]` not `List[str]`
- `dict[str, int]` not `Dict[str, int]`
- `str | None` not `Optional[str]`

---

## Testing

```python
# tests/unit/test_example.py
import pytest
from src.services.example import process_data

def test_process_data():
    result = process_data([{"id": 1}])
    assert result["count"] == 1

@pytest.mark.asyncio
async def test_async_function():
    result = await async_function()
    assert result is not None
```

Minimum 80% code coverage required.

---

## Deployment

```bash
# Docker
docker build -t app .
docker run -p 8000:8000 app

# Direct
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4
```

See `Dockerfile` for multi-stage build configuration.

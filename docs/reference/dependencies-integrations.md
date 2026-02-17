# Dependencies & Integrations

Package versions and external service integrations.

---

## Core Dependencies

- **fastapi** (0.104+): Web framework with async support
- **uvicorn** (0.24+): ASGI server
- **sqlalchemy** (2.0+): ORM with async support
- **aiohttp** (3.9+): Async HTTP client for BookWyrm
- **python-socketio** (5.10+): Socket.IO client for ABS
- **pydantic** (2.5+): Data validation
- **cryptography** (41.0+): Fernet encryption for secrets

---

## Dev Dependencies

- **pytest** + **pytest-asyncio**: Testing
- **pytest-cov**: Coverage reporting
- **black**: Code formatting
- **mypy**: Type checking
- **flake8**: Linting

---

## External Services

### Audiobookshelf
- **Protocol**: WebSocket (Socket.IO) + REST API
- **Authentication**: JWT token
- **Events**: `user_media_progress_updated`
- **Data format**: JSON with libraryItemId, progress, currentTime, duration

### BookWyrm
- **Protocol**: Session-based HTTP + Django forms
- **Authentication**: Cookies + CSRF tokens
- **Data format**: Form-encoded (not JSON)
- **Session management**: Auto-refresh on expiration

### ntfy (optional)
- **Purpose**: Push notifications
- **Usage**: Error alerts, sync completions
- **Configuration**: `NTFY_URL` environment variable

### Prometheus (optional)
- **Purpose**: Metrics collection
- **Metrics**: Sync success rate, latency, error counts
- **Endpoint**: `/metrics` (Prometheus format)

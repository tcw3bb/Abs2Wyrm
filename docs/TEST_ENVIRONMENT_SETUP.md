# Test Environment Setup Guide

This guide documents the complete setup for the Abs2Wyrm test environment with Docker containers.

## Overview

The test environment consists of:
- **Audiobookshelf (ABS)** - Running on the host at `http://192.168.0.175:13378`
- **BookWyrm (Test Instance)** - Running in Docker at `http://localhost:8081`
- **Abs2Wyrm Sync Service** - Running in Docker at `http://localhost:7632`

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Host Machine                                 │
│  ┌─────────────────────────────────────────────────────────────────┐│
│  │ Audiobookshelf (ABS)                                            ││
│  │ http://192.168.0.175:13378                                      ││
│  │ Library: 85+ audiobooks                                         ││
│  └─────────────────────────────────────────────────────────────────┘│
│                                                                      │
│  ┌─────────────────────────────────────────────────────────────────┐│
│  │ Docker Network                                                  ││
│  │ ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  ││
│  │ │ BookWyrm Test   │  │ Abs2Wyrm Sync   │  │ PostgreSQL      │  ││
│  │ │ :8081 (nginx)   │  │ :7632           │  │ (internal)      │  ││
│  │ │ :8000 (django)  │  │                 │  │                 │  ││
│  │ └─────────────────┘  └─────────────────┘  └─────────────────┘  ││
│  └─────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────┘
```

## Prerequisites

1. **Docker and Docker Compose** installed
2. **Audiobookshelf** running on host (or accessible endpoint)
3. **BookWyrm test instance** set up (see `docs/local-bookwyrm-testing.md`)

## Step 1: Configure Environment Variables

Create/update `.env` file in the project root:

```bash
# Audiobookshelf Configuration
ABS_URL=http://192.168.0.175:13378
ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...  # Your ABS API key

# BookWyrm Configuration (test instance)
BOOKWYRM_DOMAIN=host.docker.internal:8081
BOOKWYRM_USE_HTTP=true  # Use HTTP for local testing

# Security
ENCRYPTION_KEY=<your-fernet-key>  # Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Database
DATABASE_URL=sqlite+aiosqlite:///data/sync.db

# Sync Settings
PAUSE_DETECTION_MINUTES=1  # Lower for testing
AUTO_ADD_BOOKS=true

# Testing mode (disables rate limiting)
TESTING=true

# Service Configuration
PORT=8000
HOST=0.0.0.0
WORKERS=1
LOG_LEVEL=INFO
```

**Important Notes:**
- `BOOKWYRM_DOMAIN` should NOT include `http://` prefix (validator rejects it)
- Use `host.docker.internal` to access host services from Docker containers
- Set `BOOKWYRM_USE_HTTP=true` for local HTTP instances

## Step 2: Start BookWyrm Test Instance

```bash
cd /home/twebb/code/bookwyrm-local
docker compose up -d

# Verify it's running
curl -s -o /dev/null -w "%{http_code}" http://localhost:8081/
# Should return: 200
```

### Create Test User in BookWyrm

```bash
# Enter the BookWyrm web container
docker compose exec web bash

# Create admin user
python manage.py create_admin_user
# Username: absadmin
# Password: TestPass123
```

## Step 3: Build and Start Abs2Wyrm Sync Service

```bash
cd /home/twebb/code/Abs2Wyrm

# Build the Docker image (use --no-cache if dependencies changed)
docker compose build --no-cache

# Start the service
docker compose up -d

# Verify health
curl http://localhost:7632/health
# Should return: {"status":"healthy",...}
```

### Important: Environment Variable Changes

**Docker Compose does NOT reload `.env` on restart!**

If you change `.env`, you must:
```bash
docker compose down && docker compose up -d
```

NOT just:
```bash
docker compose restart  # This won't pick up .env changes!
```

## Step 4: Create API Key for Testing

```bash
# Generate an API key for the sync service
curl -X POST http://localhost:7632/api/auth/keys \
  -H "Content-Type: application/json" \
  -d '{"name": "test-key", "scope": "admin"}'

# Response includes the API key (save it!)
# {"key": "<your-generated-api-key>", ...}  # pragma: allowlist secret
```

Use this key in the `X-API-Key` header for authenticated requests.

## Step 5: Register Test User

Create a user that links ABS credentials to BookWyrm credentials:

```bash
curl -X POST http://localhost:7632/api/users \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <your-api-key>" \
  -d '{
    "username": "testuser",
    "abs_password": "your-abs-password",  # pragma: allowlist secret
    "bookwyrm_username": "absadmin",
    "bookwyrm_password": "your-bookwyrm-password"  # pragma: allowlist secret
  }'
```

## Step 6: Verify Sync is Working

Check the service logs:
```bash
docker compose logs -f sync-service
```

You should see:
```
INFO - Starting progress polling for user X...
INFO - Polling ABS for progress updates...
INFO - Tracking 85 items in library...
```

Check the status endpoint:
```bash
curl http://localhost:7632/api/status
```

## Running E2E Tests

With the test environment running:

```bash
cd /home/twebb/code/Abs2Wyrm
source venv/bin/activate

# Run e2e tests
pytest tests/e2e -v --e2e

# Expected result: 24 passed, 1 xfailed
```

## Container Management

```bash
# View logs
docker compose logs -f sync-service

# View container status
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# Restart service (picks up code changes if mounted)
docker compose restart sync-service

# Full rebuild (for dependency changes)
docker compose down
docker compose build --no-cache
docker compose up -d

# Stop everything
docker compose down
```

## Troubleshooting

### "Connection refused" to BookWyrm

1. Check BookWyrm is running: `curl http://localhost:8081/`
2. Verify `BOOKWYRM_DOMAIN` doesn't include `http://` prefix
3. Check Docker can reach host: From inside container, `curl http://host.docker.internal:8081/`

### Rate Limiting Errors in Tests

The slowapi rate limiter must be disabled for tests. Ensure:
1. `TESTING=true` is set in `.env`
2. The env var is set BEFORE starting the service

If tests still fail with rate limit errors, rebuild:
```bash
docker compose down && docker compose up -d
```

### "Anubis challenge" / CSRF Errors

The test BookWyrm instance should have Anubis DDoS protection disabled or configured to allow `host.docker.internal`.

Check `docs/reference/bookwyrm-anubis-bypass.md` for workarounds.

### Database Locked / Migration Issues

```bash
# Stop service
docker compose down

# Remove database file
rm data/sync.db

# Restart (tables auto-created on startup)
docker compose up -d
```

## Test Credentials Reference

| Service | Username | Password | Notes |
|---------|----------|----------|-------|
| BookWyrm (test) | absadmin | TestPass123 | Created via manage.py |
| ABS | - | - | Uses API key authentication |
| Sync Service | - | - | Uses API key: `bWMoxUbJbU2E4wOfWJDe5e0_6Dyms7EmQ66_e21v7rE` |

## File Locations

| File | Purpose |
|------|---------|
| `.env` | Environment configuration |
| `.env.test` | Test-specific overrides |
| `data/sync.db` | SQLite database |
| `docker-compose.yml` | Container orchestration |
| `Dockerfile` | Service image definition |

## Next Steps

Once test environment is verified:
1. Run full test suite: `pytest --ignore=tests/manual`
2. Check sync is creating mappings: `curl http://localhost:7632/api/mappings`
3. Verify progress sync to BookWyrm works manually
4. Deploy to production (see production deployment guide)

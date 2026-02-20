# Local BookWyrm Testing Guide

This guide documents how to run tests against a local BookWyrm instance for developing and debugging the book creation flow.

## ⚠️ Important Findings (Feb 19, 2026)

### Issue: Anubis DDoS Protection Blocks Automated Tests

**Symptom**: All automated tests (curl, aiohttp, requests) fail with CSRF errors or 403 Forbidden
**Root Cause**: Local BookWyrm instance has Anubis DDoS protection enabled, which requires solving JavaScript challenges
**Impact**: Cannot test book creation flow automatically without disabling Anubis or using Playwright browser automation

**Workarounds**:
1. **Disable Anubis** (recommended for local dev):
   ```bash
   cd /home/twebb/code/bookwyrm-local
   # Edit docker-compose.yml and remove the anubis service
   # Or set ENABLE_ANUBIS=false in .env if supported
   docker compose down && docker compose up -d
   ```

2. **Install Playwright** (for automated tests):
   ```bash
   cd /home/twebb/code/Abs2Wyrm
   source venv/bin/activate
   playwright install chromium
   ```

3. **Manual browser testing**: Use the BookWyrm web UI directly at http://127.0.0.1:8081

### Confirmed: Two-Step Book Creation Flow

BookWyrm's `/create-book` endpoint uses a **two-step confirm flow**:

1. **First POST** submits book metadata → returns confirm page (HTTP 200, not redirect)
2. **Second POST** confirms creation → creates book and redirects to `/book/<id>`

**Required form fields**:
- Step 1: `csrfmiddlewaretoken`, `title`, `add_author` (NOT `author` or `authors`)
- Step 2: Same as step 1, plus `parent_work=0` for new works

**Code Fix Applied**: `src/bookwyrm/client.py:create_book_from_metadata()` updated to:
- Use `add_author` instead of `author`/`authors` ✅
- Handle inline two-step flow (no separate `/create-book/confirm` URL) ✅
- Extract CSRF from confirm page HTML ✅
- Submit second POST with `parent_work=0` ✅

## Quick Start

```bash
# Navigate to BookWyrm local instance
cd /home/twebb/code/bookwyrm-local

# Start the stack
docker compose up -d

# Verify it's running
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8081/
# Should return: 200
```

## Container Management

```bash
# View running containers
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# View logs
docker compose logs -f web
docker compose logs -f nginx

# Stop the stack
docker compose down

# Stop and remove volumes (WARNING: resets database)
docker compose down -v
```

## Initial Setup

### 1. Create Admin User

After first startup, create an admin user:

```bash
# Enter web container
docker compose exec web bash

# Create admin user (follow prompts)
python manage.py create_admin_user
```

Example session:
```
Username: admin
Email: admin@localhost
Password: (enter a secure password)
```

**Admin code for this instance**: `c5cd44fa-9859-4a12-8fb3-a5d8f6c3cce7`

### 2. Configure Abs2Wyrm

Add to your `.env` file:

```bash
# Point to local BookWyrm
BOOKWYRM_DOMAIN=127.0.0.1:8081
BOOKWYRM_USE_SSL=false

# Or set the full URL in your code/config
```

### 3. Update User Credentials

After creating the admin user in BookWyrm, update the database or create a test user:

```bash
# Create a test user in Abs2Wyrm database with BookWyrm credentials
# Or update existing user:
# - bookwyrm_username: admin
# - bookwyrm_password: (the password you set above)
```

## Docker Compose Services

| Service | Port | Description |
|---------|------|-------------|
| web | 8000 | Django application |
| nginx | 8081 | Reverse proxy (exposed port) |
| db | 5432 | PostgreSQL database |
| redis_broker | 6379 | Celery message broker |
| redis_activity | 6379 | Activity stream |
| celery_worker | - | Background tasks |
| celery_beat | - | Scheduled tasks |
| flower | 8888 | Celery monitoring |
| anubis | - | DDoS protection |

## Testing Book Creation

### Important Notes

BookWyrm's `/create-book` endpoint uses a **two-step confirm flow**:
1. First POST submits book metadata → returns confirm page
2. Second POST confirms creation → creates book and redirects to `/book/<id>`

The form uses `add_author` (not `author`) for author names.

### Manual API Test

```bash
# Step 1: Login
CSRF=$(curl -s -c /tmp/bw_cookies.txt http://127.0.0.1:8081/login/ | \
  grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+')

curl -s -c /tmp/bw_cookies.txt -b /tmp/bw_cookies.txt \
  -d "csrfmiddlewaretoken=$CSRF&localname=absadmin&password=TestPass123" \
  http://127.0.0.1:8081/login/

# Step 2: Get CSRF from create-book page
CSRF=$(curl -s -b /tmp/bw_cookies.txt http://127.0.0.1:8081/create-book/ | \
  grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+')

# Step 3: First POST - submit book metadata (goes to confirm page)
curl -s -c /tmp/bw_cookies.txt -b /tmp/bw_cookies.txt \
  -d "csrfmiddlewaretoken=$CSRF&title=Test+Book&add_author=Test+Author" \
  http://127.0.0.1:8081/create-book/ > /tmp/create_response.html

# Step 4: Get CSRF from confirm response
CSRF2=$(grep -oP 'name="csrfmiddlewaretoken" value="\K[^"]+' /tmp/create_response.html | head -1)

# Step 5: Second POST - confirm creation
curl -L -c /tmp/bw_cookies.txt -b /tmp/bw_cookies.txt \
  -d "csrfmiddlewaretoken=$CSRF2&title=Test+Book&add_author=Test+Author&parent_work=0&cover-url=" \
  http://127.0.0.1:8081/create-book/
```

### Verify Book Created

```bash
# Search for the book
curl -s -b /tmp/bw_cookies.txt \
  "http://127.0.0.1:8081/search?q=Test+Book&type=book" | \
  grep -i "test book"
```

### Using Abs2Wyrm Tests

```bash
# Run book create related tests
pytest tests/unit/test_book_create_api.py -v
pytest tests/unit/test_book_create_request_service.py -v
pytest tests/integration/test_book_create_approval_flow.py -v
```

## Common Issues

### "Connection refused" on localhost

Ensure nginx is routing correctly:
```bash
docker compose logs nginx | tail -20
```

### Database not initialized

```bash
# Re-run migrations
docker compose exec web python manage.py migrate
```

### Create user fails

```bash
# Check if admin already exists
docker compose exec web python manage.py list_users
```

## Resetting the Instance

To start fresh:

```bash
cd /home/twebb/code/bookwyrm-local
docker compose down -v
docker compose up -d

# Wait for web to be healthy
docker compose wait web

# Recreate admin
docker compose exec web python manage.py create_admin_user
```

## Environment Variables Reference

Key settings in `.env`:

```bash
DOMAIN=127.0.0.1:8081
DEBUG=true
NGINX_SETUP=reverse_proxy
PORT=8081
POSTGRES_PASSWORD=your_secure_password
SECRET_KEY=your_secret_key
```

## Accessing Flower (Celery Monitoring)

```
http://127.0.0.1:8888
```

Default credentials are set in your `.env` file.

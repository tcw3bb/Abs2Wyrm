# Configuration Reference

## Environment File

Copy `.env.example` to `.env` and customize for your setup:

```bash
cp .env.example .env
nano .env
```

---

## Required Variables

### Audiobookshelf

```bash
ABS_URL=http://your-abs-server:13378
```

Base URL of Audiobookshelf server.

**Examples:**
- `http://localhost:13378` (local)
- `http://192.168.1.100:13378` (LAN)
- `https://audiobooks.example.com` (HTTPS)

### BookWyrm

```bash
BOOKWYRM_DOMAIN=bookwyrm.example.com
```

BookWyrm instance domain (without https://).

**Examples:**
- `bookwyrm.social` (public instance)
- `bookwyrm.example.com` (self-hosted)
- `localhost:8000` (local testing)

```bash
BOOKWYRM_USE_HTTP=false
```

Use HTTP for local testing only. Set to `false` for production HTTPS.

### Security

```bash
ENCRYPTION_KEY=your_fernet_key_here
```

**Generate a key:**
```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Encrypts passwords and session cookies in database.

**IMPORTANT:** Keep this secret and backed up. Credentials cannot be recovered without it.

### Database

```bash
DATABASE_URL=sqlite+aiosqlite:////data/sync.db
```

SQLite database path (use 4 slashes for absolute paths in Docker).

Stores:
- User credentials (encrypted)
- Book mappings (ABS ↔ BookWyrm)
- Sync state and progress

---

## User Setup

Choose one method based on your needs.

### Single User (Environment Variables)

Auto-creates user on startup. Recommended for single-user deployments.

```bash
DEFAULT_USER_USERNAME=myusername
DEFAULT_USER_ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
DEFAULT_USER_BOOKWYRM_USERNAME=mybookwyrmuser
DEFAULT_USER_BOOKWYRM_PASSWORD=MySecurePass123!
```

**Get Audiobookshelf API key:**
1. Open Audiobookshelf web interface
2. Settings → Account
3. Click "Generate API Token"
4. Copy token (starts with `eyJhbGciO...`)

### Multiple Users (API Registration)

For multi-user setups, register users via API:

```bash
curl -X POST http://localhost:8000/api/users \
  -H "Content-Type: application/json" \
   -d '{
     "username": "myusername",
     "abs_api_key": "your_audiobookshelf_api_token",  # pragma: allowlist secret
     "bookwyrm_username": "mybookwyrmuser",
     "bookwyrm_password": "MySecurePass123!"  # pragma: allowlist secret
   }'
```

---

## Optional Variables

### Sync Behavior

```bash
AUTO_ADD_BOOKS=true
```

Automatically add books to BookWyrm when matched. If `false`, books require manual approval via API.

```bash
PAUSE_DETECTION_MINUTES=2
```

Minutes of inactivity before session is treated as paused (default: 2).

```bash
MIN_PROGRESS_CHANGE=5
```

Minimum progress % change to trigger sync (default: 5). Prevents noise from tiny progress updates.

```bash
MAX_PROGRESS_CHANGE=25
```

Maximum progress % change in single update (default: 25). Prevents accidental skips from triggering completion.

```bash
BOOKWYRM_DAILY_LIMIT=20
```

Maximum books to create per day (default: 20). BookWyrm rate limit to prevent spam.

### Timezone

```bash
SYNC_TIMEZONE=America/New_York
```

IANA timezone for converting ABS timestamps to BookWyrm dates. Used for `start_date` and `finish_date` fields.

**Common examples:**
- `America/New_York`
- `America/Los_Angeles`
- `Europe/London`
- `Europe/Paris`
- `Asia/Tokyo`
- `Australia/Sydney`

[Full list of IANA timezones](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)

### Book Creation (Bulk Operations)

```bash
ENABLE_BOOK_CREATE=true
```

Enable automatic book creation in BookWyrm when backfilling.

```bash
BOOK_CREATE_APPROVAL_MODE=none
```

Auto-approve book creation (`none`) or require manual approval (`manual`).

### Monitoring - ntfy

```bash
ENABLE_NTFY=false
NTFY_URL=https://ntfy.sh/your-topic-name
```

Push notifications for book events (added, completed, errors). See [docs/MONITORING.md](MONITORING.md).

### Monitoring - Webhooks

```bash
ENABLE_WEBHOOKS=false
WEBHOOK_URL=https://your-webhook.com/endpoint
```

Send events to custom endpoints. See [docs/MONITORING.md](MONITORING.md).

### Logging

```bash
LOG_LEVEL=INFO
```

Logging verbosity. Options: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`.

---

## Docker Environment

When running in Docker, set variables in `.env` file. Docker Compose loads them automatically:

```yaml
# docker-compose.yml automatically uses .env
services:
  audiobook-sync:
    env_file:
      - .env
```

To override, pass via command line:

```bash
docker run -e LOG_LEVEL=DEBUG audiobook-sync:latest
```

---

## Validation

Check configuration before starting:

```bash
# Basic config validation
curl http://localhost:8000/health

# Detailed status (includes database check)
curl http://localhost:8000/status
```

If service fails to start, check logs:

```bash
docker logs audiobook-sync
```

Common issues:
- Missing `ENCRYPTION_KEY` - service won't start
- Invalid `DATABASE_URL` - database connection fails
- Wrong `BOOKWYRM_DOMAIN` - authentication fails
- Invalid `ABS_URL` - cannot connect to Audiobookshelf

---

## Examples

### Local Development

```bash
ABS_URL=http://localhost:13378
BOOKWYRM_DOMAIN=localhost:8000
BOOKWYRM_USE_HTTP=true
ENCRYPTION_KEY=<generated_key>
DATABASE_URL=sqlite+aiosqlite:///./sync.db
LOG_LEVEL=DEBUG
```

### Self-Hosted Production

```bash
ABS_URL=https://audiobooks.example.com
BOOKWYRM_DOMAIN=bookwyrm.example.com
BOOKWYRM_USE_HTTP=false
ENCRYPTION_KEY=<generated_key>
DATABASE_URL=sqlite+aiosqlite:////data/sync.db
LOG_LEVEL=INFO
ENABLE_NTFY=true
NTFY_URL=https://ntfy.sh/my-sync-topic
SYNC_TIMEZONE=America/New_York
```

### Multi-User Setup

```bash
# Don't set DEFAULT_USER_* (use API registration instead)
ENABLE_BOOK_CREATE=true
BOOK_CREATE_APPROVAL_MODE=none
BOOKWYRM_DAILY_LIMIT=50
LOG_LEVEL=INFO
```

### High-Volume Setup

```bash
BOOKWYRM_DAILY_LIMIT=100
MIN_PROGRESS_CHANGE=1
PAUSE_DETECTION_MINUTES=5
AUTO_ADD_BOOKS=true
LOG_LEVEL=WARNING  # Reduce noise
ENABLE_NTFY=true
ENABLE_WEBHOOKS=true
```

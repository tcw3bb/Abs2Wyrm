# Production Deployment Guide

## Overview
This guide covers deploying the Abs2Wyrm sync service to your production server with BookWyrm at `bookwyrm.example.com`.

## Prerequisites
- Docker and Docker Compose installed on production server
- Access to Audiobookshelf at `https://audiobooks.example.com`
- Access to BookWyrm at `https://bookwyrm.example.com`
- BookWyrm user credentials for sync service
- Audiobookshelf API key

## Pre-Deployment Checklist

### 1. Code Changes Summary
The following production-ready features were added and tested:

✅ **HTTP/HTTPS Protocol Support**
- Added `BOOKWYRM_USE_HTTP` setting (default: `false` for production HTTPS)
- Modified `BookWyrmClient.from_user()` to accept optional `base_url` parameter
- Tested with local POC using HTTP, production will use HTTPS

✅ **Book Creation with Start Dates**
- Books created via approval workflow now include `start_date` from ABS `started_at` timestamp
- Verified with test books showing correct start dates in BookWyrm

✅ **Edge Cases Tested**
- Finished books (100% progress) with finish_date ✅
- ASIN-only books (no ISBN) ✅
- Books with special characters ✅
- Cover image upload from ABS ✅

✅ **Progress Poller Optimization**
- Reverted to tracking only 5 most recent finished books (saves API calls)
- Still tracks all in-progress books

### 2. Environment Configuration

Copy `.env.production.example` to `.env` on production server and configure:

```bash
# Critical Settings to Configure:
BOOKWYRM_DOMAIN=bookwyrm.example.com
BOOKWYRM_USE_HTTP=false  # Use HTTPS in production
ABS_URL=https://audiobooks.example.com

# Security (MUST CHANGE):
ENCRYPTION_KEY=<generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
BOOK_CREATE_APPROVAL_SECRET=<generate strong random secret>

# Public URL for approval links:
PUBLIC_BASE_URL=https://<your-sync-service-domain>

# Notifications (configure your ntfy topic):
NTFY_URL=https://ntfy.sh/<your-private-topic>
NTFY_SERVER_URL=https://ntfy.sh
```

### 3. BookWyrm Anubis DDoS Protection

**IMPORTANT**: Production BookWyrm has Anubis DDoS protection enabled.

The sync service includes automatic Anubis bypass:
1. **HTTP Solver** (primary): Detects and solves challenges via API
2. **Playwright Fallback**: Uses browser automation if HTTP solver fails

**Testing Recommendation**: Before full deployment, test authentication:

```bash
# Test BookWyrm login with production credentials
docker exec audiobook-sync python3 -c "
import asyncio
from src.bookwyrm.session import BookWyrmSession

async def test_login():
    session = BookWyrmSession(
        domain='bookwyrm.example.com',
        username='your-username',
        password='your-password'  # pragma: allowlist secret
    )
    await session.initialize()
    await session.login()
    print('✓ Login successful!')
    await session.close()

asyncio.run(test_login())
"
```

### 4. User Setup

Create a sync user in the service database:

```bash
docker exec -it audiobook-sync python3 -c "
import asyncio
from src.database.session import AsyncSessionLocal
from src.database.models import User
from src.database.encryption import encrypt_password
from datetime import datetime, timezone

async def create_user():
    async with AsyncSessionLocal() as session:
        user = User(
            username='your-username',
            bookwyrm_username='your-bookwyrm-username',
            bookwyrm_password=encrypt_password('your-bookwyrm-password'),
            abs_api_key=encrypt_password('your-abs-api-key'),
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            auto_add_books=True,
            pause_detection_minutes=60,
            min_progress_change=5
        )
        session.add(user)
        await session.commit()
        print(f'✓ User created: {user.username} (ID: {user.id})')

asyncio.run(create_user())
"
```

## Deployment Steps

### 1. Transfer Files to Production Server

```bash
# From your local machine, rsync the project
rsync -avz --exclude '.git' --exclude '__pycache__' --exclude 'data/' \
  /path/to/Abs2Wyrm/ \
  user@production-server:/opt/abs2wyrm/
```

### 2. Configure Environment

```bash
# On production server
cd /opt/abs2wyrm
cp .env.production.example .env
nano .env  # Edit with your production values
```

### 3. Start the Service

```bash
# Build and start containers
docker-compose up -d --build

# Check logs
docker-compose logs -f sync-service
```

### 4. Verify Service Health

```bash
# Check health endpoint
curl http://localhost:7632/health

# Expected response:
# {"status":"healthy","database":"connected","encryption":"ok","abs_reachable":true,"bookwyrm_reachable":true}
```

### 5. Create Initial User (if not already done)

See step 4 in Pre-Deployment Checklist above.

### 6. Monitor Initial Sync

```bash
# Watch logs for progress polling
docker-compose logs -f sync-service | grep "progress_poller\|book_create"

# Expected output:
# - Polling every 30 seconds
# - Detecting books with progress
# - Creating book_create_requests for missing books
# - Sending ntfy notifications for approval
```

## Post-Deployment Verification

### 1. Test Book Creation Approval Flow

1. Service detects a new book in ABS
2. Creates `book_create_request` with status="pending"
3. Sends ntfy notification with approval link
4. Click approval link
5. Book is created in BookWyrm
6. Mapping is created in sync database
7. Future progress updates sync automatically

### 2. Monitor Database

```bash
# Check book_create_requests
docker exec audiobook-sync sqlite3 /data/sync.db \
  "SELECT status, COUNT(*) FROM book_create_requests GROUP BY status;"

# Check book_mappings
docker exec audiobook-sync sqlite3 /data/sync.db \
  "SELECT COUNT(*) FROM book_mappings;"

# Check users
docker exec audiobook-sync sqlite3 /data/sync.db \
  "SELECT id, username, is_active FROM users;"
```

### 3. Test Progress Sync

1. Update progress on a synced book in Audiobookshelf
2. Wait 30-60 seconds for poll
3. Check logs for sync activity
4. Verify progress updated in BookWyrm

## Troubleshooting

### Anubis Challenge Issues

If you see repeated "Anubis challenge detected" messages:

1. Check BookWyrm logs for rate limiting or IP blocks
2. Verify Playwright is installed: `docker exec audiobook-sync playwright --version`
3. Test manual login in browser with same credentials
4. Consider increasing `BOOKWYRM_MAX_REQUESTS_PER_MINUTE` if hitting rate limits

### Authentication Failures

```bash
# Clear cached session
docker exec audiobook-sync sqlite3 /data/sync.db \
  "UPDATE users SET bookwyrm_session=NULL, session_expires_at=NULL WHERE id=1;"

# Restart service
docker-compose restart sync-service
```

### Database Connection Issues

```bash
# Check database file permissions
docker exec audiobook-sync ls -la /data/sync.db

# Should be owned by appuser (UID 1000)
# If not: docker exec -u root audiobook-sync chown appuser:appuser /data/sync.db
```

### High Memory Usage (Playwright)

If Playwright uses excessive memory, consider:
- Increasing container memory limit in docker-compose.yml
- Restarting service periodically via cron
- Using HTTP solver exclusively (disable Playwright fallback in code)

## Maintenance

### Daily Checks

```bash
# Check service health
curl http://localhost:7632/health

# Review error logs
docker-compose logs --tail=100 sync-service | grep -i error
```

### Weekly Tasks

1. Review failed book_create_requests
2. Check ntfy notification delivery
3. Verify progress sync accuracy for sample books
4. Monitor database size

### Backup Strategy

```bash
# Backup database daily
docker exec audiobook-sync sqlite3 /data/sync.db ".backup /data/sync_backup_$(date +%Y%m%d).db"

# Keep 7 days of backups
find /opt/abs2wyrm/data -name "sync_backup_*.db" -mtime +7 -delete
```

## Rollback Procedure

If issues arise:

```bash
# Stop service
docker-compose down

# Restore previous database backup
cp /opt/abs2wyrm/data/sync_backup_YYYYMMDD.db /opt/abs2wyrm/data/sync.db

# Restart with previous image
docker-compose up -d
```

## Performance Tuning

### Optimize for Many Books (100+)

```yaml
# docker-compose.yml adjustments
services:
  sync-service:
    deploy:
      resources:
        limits:
          memory: 2G
        reservations:
          memory: 512M
```

### Reduce API Calls

- `MIN_PROGRESS_CHANGE=10` (only sync 10%+ changes)
- `PROGRESS_POLL_INTERVAL_SECONDS=60` (poll less frequently)
- Keep `recent_finished = finished[:5]` in progress_poller.py

### Increase Throughput

- `BOOKWYRM_MAX_REQUESTS_PER_MINUTE=60` (if BookWyrm allows)
- `BOOK_CREATE_MAX_PER_DAY=10` (if you need faster backlog import)

## Security Considerations

1. **Secrets Management**: Store `ENCRYPTION_KEY` and `BOOK_CREATE_APPROVAL_SECRET` securely
2. **Network Isolation**: Consider running sync service in private network
3. **Access Control**: Restrict approval URLs to trusted IPs if possible
4. **Audit Logging**: Review sync.db periodically for suspicious activity
5. **HTTPS Only**: Never use `BOOKWYRM_USE_HTTP=true` in production

## Support

For issues:
1. Check logs: `docker-compose logs -f sync-service`
2. Review TROUBLESHOOT.md for known issues
3. Check BookWyrm and Audiobookshelf service status
4. Verify network connectivity between services

## Success Metrics

After deployment, you should see:
- ✅ Service health check returns "healthy"
- ✅ Progress polling runs every 30-60 seconds
- ✅ Books with progress are detected
- ✅ Book creation approval notifications sent via ntfy
- ✅ Approved books created successfully in BookWyrm
- ✅ Progress updates sync within 1-2 minutes
- ✅ No repeated authentication failures
- ✅ Anubis challenges bypassed automatically

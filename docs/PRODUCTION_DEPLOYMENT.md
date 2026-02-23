# Production Deployment Guide

Deploy Abs2Wyrm to sync your Audiobookshelf listening progress with bookwyrm.social.

## Production Target

- **BookWyrm Instance**: https://bookwyrm.social (public flagship instance)
- **Anubis Protection**: Yes - DDoS protection enabled, requires automated bypass
- **Deployment Model**: Sync service on separate server connecting to remote BookWyrm

## Prerequisites

1. **Audiobookshelf** running and accessible from your deployment server
2. **bookwyrm.social account** - Create at https://bookwyrm.social
3. **Docker & Docker Compose** on your deployment server
4. **Network access** to both ABS and bookwyrm.social from the deployment server

## Deployment Steps

### 1. Clone Repository

```bash
git clone ssh://git@192.168.0.163:555/twebb/Abs2Wyrm.git
cd Abs2Wyrm
```

### 2. Create Production Environment File

Create `.env` based on the production template:

```bash
cp docs/env.production.template .env
```

Edit `.env` with your values:

```bash
# Required - Your Audiobookshelf URL (accessible from this server)
ABS_URL=http://your-abs-server:13378

# Required - BookWyrm domain (no https://, no trailing slash)
BOOKWYRM_DOMAIN=bookwyrm.social

# Required - Generate a new encryption key for production
# Run: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
ENCRYPTION_KEY=your-generated-key-here

# Your bookwyrm.social credentials
DEFAULT_USER_USERNAME=your-abs-username
DEFAULT_USER_ABS_API_KEY=your-abs-api-key
DEFAULT_USER_BOOKWYRM_USERNAME=your-bookwyrm-username
DEFAULT_USER_BOOKWYRM_PASSWORD=YourSecureP@ssw0rd!

# Optional but recommended - notifications
NTFY_ENABLED=true
NTFY_TOPIC=abs2wyrm-your-unique-topic

# Production settings
LOG_LEVEL=INFO
DRY_RUN=false
```

### 3. Build and Deploy

```bash
# Build the Docker image (includes Playwright for Anubis bypass)
docker compose build

# Start the service
docker compose up -d

# Check logs
docker compose logs -f sync-service
```

### 4. Verify Deployment

```bash
# Check health endpoint
curl http://localhost:7632/health

# Check API docs
# Open http://your-server:7632/docs in browser
```

## Anubis Bypass (Automatic)

bookwyrm.social uses Anubis DDoS protection. The sync service handles this automatically:

1. **Stage 1**: HTTP-based SHA256 proof-of-work solver (fast)
2. **Stage 2**: Playwright browser automation (fallback, 100% reliable)

The Docker image includes Chromium for Playwright. No additional setup needed.

### Monitoring Anubis Bypass

Check logs for Anubis-related messages:

```bash
docker compose logs sync-service | grep -i anubis
```

Successful bypass:
```
INFO: Anubis challenge detected, solving...
INFO: Anubis solved via HTTP solver
```

Or fallback:
```
WARNING: HTTP solver failed, using Playwright fallback
INFO: Playwright bypass successful, cookies transferred
```

## Security Considerations

### Credentials

- **ENCRYPTION_KEY**: Generate a unique key for production. Do not reuse from dev/test.
- **BookWyrm password**: Must meet complexity requirements (12+ chars, mixed case, numbers, symbols)
- **ABS API key**: Recommended over password for Audiobookshelf

### Network Security

- The sync service only needs outbound HTTPS to bookwyrm.social
- Consider firewall rules to restrict inbound access to the API port (7632)
- Use a reverse proxy (nginx/caddy) with TLS if exposing publicly

### Docker Security

The included `docker-compose.yml` has security hardening:
- Non-root user (UID 1000)
- Read-only root filesystem
- Dropped Linux capabilities
- Resource limits (CPU, memory, pids)
- No privilege escalation

## Monitoring & Alerts

### ntfy.sh Integration

Enable push notifications for sync events:

```bash
NTFY_ENABLED=true
NTFY_SERVER_URL=https://ntfy.sh
NTFY_TOPIC=abs2wyrm-your-unique-topic
NTFY_PRIORITY=default
```

Subscribe in the ntfy app to receive:
- Sync completion notifications
- Authentication failures
- Error alerts

### Prometheus Metrics

Metrics available at `/metrics` (enabled by default):

```bash
curl http://localhost:7632/metrics
```

## Troubleshooting

### "Anubis challenge failed repeatedly"

bookwyrm.social may have updated Anubis. Check for:
1. Updated Playwright in requirements.txt
2. Changes to Anubis challenge format

### "Authentication failed"

1. Verify bookwyrm.social credentials are correct
2. Check if your account is locked/suspended
3. Try logging in manually via browser first

### "Connection refused to ABS"

1. Verify ABS_URL is correct and accessible from deployment server
2. Check firewall rules between servers
3. Ensure ABS is running

### Service crashes on startup

```bash
# Check detailed logs
docker compose logs --tail=100 sync-service

# Common issues:
# - Missing ENCRYPTION_KEY
# - Invalid BOOKWYRM_DOMAIN format (don't include https://)
# - Database permissions
```

## Updating

```bash
cd Abs2Wyrm
git pull
docker compose down
docker compose build --no-cache
docker compose up -d
```

## Related Documentation

- [Test Environment Setup](TEST_ENVIRONMENT_SETUP.md) - Local testing with BookWyrm instance
- [BookWyrm Anubis Bypass](reference/bookwyrm-anubis-bypass.md) - Technical details on Anubis solver
- [Configuration Notes](reference/configuration-notes.md) - All environment variables

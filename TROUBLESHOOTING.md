# Troubleshooting

Common issues and how to fix them.

---

## Service Won't Start

### Permission denied: `/data/logs`

The container runs as UID 1000. The data directory on the host must be owned by that user.

```bash
mkdir -p data/logs
chown -R 1000:1000 data
```

### `jinja2 must be installed`

Rebuild the Docker image after updating dependencies:

```bash
docker-compose up -d --build
```

### `ENCRYPTION_KEY environment variable not set`

Generate a key and add it to your `.env`:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## No Sync Activity

### "No active users found" in logs

The default user wasn't created. Check that all required env vars are set:

```bash
DEFAULT_USER_USERNAME=your-username
DEFAULT_USER_BOOKWYRM_USERNAME=your-bookwyrm-user
DEFAULT_USER_BOOKWYRM_PASSWORD=your-password
DEFAULT_USER_ABS_API_KEY=your-abs-token
```

Get your ABS API key: **Settings → Account → Generate API Token**

Restart the service after adding them — the user is created on startup.

### Books not syncing

1. Verify `ABS_URL` is reachable from inside the container:
   ```bash
   docker exec audiobook-sync curl -f $ABS_URL/ping
   ```
2. Check `MIN_PROGRESS_CHANGE` — default is 5%. Progress changes smaller than this are ignored.
3. Check `PAUSE_DETECTION_MINUTES` — sync is suppressed while paused.
4. Confirm the book has an ISBN or ASIN in Audiobookshelf metadata. Without one, auto-matching will fail.

### Progress not updating in BookWyrm

1. Check logs for match failures:
   ```bash
   docker logs audiobook-sync | grep "No mapping found"
   ```
2. If no ISBN/ASIN, create a manual mapping:
   ```bash
   docker exec -it audiobook-sync python -m src.cli map <abs_id> <bookwyrm_id>
   ```
   Get the BookWyrm book ID from its URL: `.../book/1894739` → `1894739`

---

## Authentication Failures

### BookWyrm login failing repeatedly

1. Verify credentials are correct by logging in manually in a browser.
2. Clear the cached session and restart:
   ```bash
   docker exec audiobook-sync sqlite3 /data/sync.db \
     "UPDATE users SET bookwyrm_session=NULL, session_expires_at=NULL;"
   docker-compose restart sync-service
   ```

### Anubis challenge errors

BookWyrm instances with Anubis DDoS protection require browser automation to log in. The service handles this automatically via Playwright. If it fails repeatedly:

1. Check Playwright is available: `docker exec audiobook-sync playwright --version`
2. Check if your IP is rate-limited or blocked by the BookWyrm instance.
3. See [docs/bookwyrm-anubis-bypass.md](docs/reference/bookwyrm-anubis-bypass.md) for details.

---

## Database Issues

### Migration errors on startup

If the database schema is out of date, run migrations manually:

```bash
docker exec -it audiobook-sync python -m src.database.migrations.run_all
```

### High memory usage

Playwright (used for Anubis bypass) can consume significant memory. If this is an issue:

- Increase the container memory limit in `docker-compose.yml`
- Or restart the service periodically via cron

---

## Checking Logs

```bash
# Live logs
docker-compose logs -f sync-service

# Last 100 lines
docker-compose logs --tail=100 sync-service

# Filter for errors only
docker-compose logs sync-service | grep -i error
```

---

## Still stuck?

Open an issue on [GitHub](https://github.com/tcw3bb/Abs2Wyrm/issues) with your logs (redact any credentials first).

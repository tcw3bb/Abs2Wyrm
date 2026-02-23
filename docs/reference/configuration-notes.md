# Configuration Notes

Environment setup and configuration management.

---

## Environment Variables

```bash
# Audiobookshelf
ABS_URL=http://audiobookshelf:8080

# BookWyrm
# Production: bookwyrm.social (public instance, Anubis-protected)
# Self-hosted: your-domain.com (may or may not have Anubis)
BOOKWYRM_DOMAIN=bookwyrm.social

# Encryption (generate with Fernet.generate_key())
ENCRYPTION_KEY=<base64-encoded-key>

# Sync Settings
AUTO_ADD_BOOKS=true
PAUSE_DETECTION_MINUTES=2
MIN_PROGRESS_CHANGE=5

# Monitoring
NTFY_URL=https://ntfy.sh/your-topic
ENABLE_WEBHOOKS=true
WEBHOOK_URL=https://your-server.com/webhook

# Logging
LOG_LEVEL=INFO
LOG_PATH=/data/logs/sync.log
```

---

## Generate Encryption Key

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## Database Path

- **Production** (Docker): `/data/sync.db`
- **Development**: `./data/sync.db`

---

## Multi-User Database Design

Design for multi-user from day one to avoid migration pain:
- `users` table with encrypted credentials
- All mappings include `user_id` foreign key
- UNIQUE constraints: `(user_id, abs_library_item_id)`
- Foreign key cascade: `ON DELETE CASCADE`

---

## Ideas & Decisions

### Parallel AI Agent Implementation
Implementation designed for 3+ AI agents working simultaneously:
- Each phase divided into parallel tasks
- Agents assigned specific files to avoid conflicts
- Integration agent combines work after each phase
- MASTER_TODO.md tracks all progress (never delete items)

### Multi-User Support from Day One
Database schema supports multiple users from start:
- Avoids painful migration later
- Each user has separate sync settings
- User data properly isolated
- Scales to household/small team use

### Defense-in-Depth Security
Multiple layers of security:
1. Encryption at rest (Fernet for passwords/sessions)
2. Input validation (Pydantic schemas)
3. Rate limiting (prevent abuse)
4. CSRF protection (all BookWyrm POST requests)
5. Session management (auto-refresh, timeout detection)
6. No secrets in git (.env excluded)

### Monitoring Strategy
Three complementary approaches:
1. **ntfy**: Immediate alerts (errors, completions)
2. **Webhooks**: Custom integrations (automation)
3. **Prometheus**: Trends and dashboards (observability)

### Manual Mapping Escape Hatch
Not all books will auto-match - provide manual override:
- API endpoints for creating/updating mappings
- List unmatched books
- Search suggestions from BookWyrm
- Simple web UI for management

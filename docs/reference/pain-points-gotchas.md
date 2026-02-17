# Pain Points & Gotchas

Common pitfalls and their solutions specific to this project.

---

## BookWyrm CSRF Token Handling

- CSRF token is in cookies as `csrftoken`
- Must be included in POST data as `csrfmiddlewaretoken` (note the "token" suffix)
- Token can expire - always get fresh token before POST
- Django may also require `X-CSRFToken` header in some cases

---

## Session Expiration Detection

- BookWyrm sessions expire after inactivity
- Returns 401 or redirects to /login when expired
- Must detect expiration and re-login automatically
- Store session expiry time in database

---

## Pause Detection Strategy

Multiple triggers needed (not just timeout):
- **Inactivity**: 2 minutes (configurable)
- **Progress delta**: Sync every 5% change
- **Explicit pause**: If ABS sends pause event
- **Completion**: Always sync when `isFinished=true`
- **Minimum interval**: Never sync more than once per 60 seconds

---

## Book Matching False Positives

70% confidence causes wrong matches. Use tiered approach:
- **95%+**: Auto-add (ISBN/ASIN exact match)
- **90-94%**: Auto-add with logging (high fuzzy match)
- **80-89%**: Flag for manual review (medium confidence)
- **<80%**: Skip with warning (too low)

---

## BookWyrm Authentication: Critical Understanding

**BookWyrm uses TWO different authentication methods**:
1. **User Actions** (what we're implementing): Session-based authentication with cookies + CSRF tokens
2. **Federation** (server-to-server): ActivityPub with HTTP signatures

**CRITICAL**: We are NOT implementing a federated server. We are acting as a USER.

**Correct Implementation**:
```python
# Step 1: GET /login to get CSRF token
response = session.get('https://bookwyrm.example.com/login')
csrf_token = session.cookies.get('csrftoken')

# Step 2: POST login with credentials
session.post('/login', data={
    'username': username,
    'password': password,
    'csrfmiddlewaretoken': csrf_token
})

# Step 3: All subsequent requests use session + CSRF
session.post('/reading-status/start', data={
    'book': book_id,
    'csrfmiddlewaretoken': session.cookies.get('csrftoken')
})
```

**All BookWyrm POST requests require**:
- Valid session cookie (from login)
- CSRF token in request data
- Form-encoded data (not JSON)

---

## BookWyrm Anubis DDoS Protection Bypass

**See [BookWyrm Anubis Bypass Guide](bookwyrm-anubis-bypass.md) for detailed implementation of:**
- Two-stage bypass strategy (HTTP solver + Playwright fallback)
- Setup requirements and Docker configuration
- Production usage patterns
- Key implementation files

---

## Audiobookshelf WebSocket Events

- Use Socket.IO, not raw WebSocket
- Authenticate with JWT token in `auth` parameter
- Key event: `user_media_progress_updated`
- Progress data includes: `libraryItemId`, `progress` (0.0-1.0), `currentTime`, `duration`, `isFinished`
- No explicit "stopped listening" event - must infer from inactivity

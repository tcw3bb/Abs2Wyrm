# Research Findings

**Project**: Audiobookshelf to BookWyrm Sync  
**Date**: February 8, 2026  
**Status**: Research Complete

---

## Executive Summary

This document contains comprehensive research findings for building an automated synchronization service between Audiobookshelf (self-hosted audiobook server) and BookWyrm (federated social reading platform).

**Key Findings**:
- ✅ BookWyrm is the best alternative to StoryGraph (proper API, self-hosted, privacy-focused)
- ✅ Audiobookshelf WebSocket provides real-time progress updates
- ⚠️ BookWyrm uses session-based authentication, NOT ActivityPub HTTP signatures for user actions
- ✅ Multi-user support required from day one for scalability

---

## 1. Audiobookshelf API

### API Overview
- **Documentation**: https://api.audiobookshelf.org/ (marked as out-of-date but comprehensive)
- **License**: GPL-3.0
- **Repository**: https://github.com/advplyr/audiobookshelf
- **Current Version**: v2.32.1 (December 2025)

### Authentication

**Bearer Token (JWT)**:
```http
Authorization: Bearer <token>
```

**Alternative (GET parameter)**:
```
?token=<token>
```

**OAuth2**: Full OAuth2 flow with PKCE supported

**Token Sources**:
1. Login API: `POST /login` returns user object with token
2. Admin UI: Config → Users page
3. OAuth2 flow

### Key Endpoints

**Libraries & Items**:
```
GET /api/libraries              # Get all libraries
GET /api/libraries/{id}/items   # Get library items  
GET /api/items/{id}             # Get specific item
```

**Progress Tracking**:
```
GET /api/me/progress/{id}       # Get progress for item
POST /api/me/progress           # Create/update progress
POST /api/me/progress/batch     # Batch update
GET /api/me/items-in-progress   # Currently in progress
```

**Sessions**:
```
GET /api/me/listening-sessions  # Get listening history
POST /api/sessions/local        # Sync local session
POST /api/sessions/{id}/close   # Close session
```

### WebSocket System

**Protocol**: Socket.IO  
**Path**: `/socket.io`  
**Transport**: WebSockets only (no polling)

**Authentication**:
```python
import socketio

sio = socketio.Client()
sio.connect(
    abs_url.replace('http://', 'ws://'),
    transports=['websocket'],
    auth={'token': jwt_token}
)
```

**Key Events**:
- `user_media_progress_updated` - Progress changed (any device)
- `user_item_progress_updated` - Alternative progress event
- `auth` - Authentication event

**Progress Event Data**:
```json
{
  "libraryItemId": "li_bufnnmp4y5o2gbbxfm",
  "progress": 0.435,              // 0.0-1.0
  "currentTime": 632.57,          // seconds
  "duration": 1454.18,            // seconds
  "isFinished": false,
  "lastUpdate": 1668586015691     // timestamp
}
```

### Metadata Structure

**Available Fields**:
- Title, subtitle, author, narrator
- Series, genres, tags
- Published year, publisher
- **ISBN** (critical for matching)
- **ASIN** (Amazon ID for matching)
- Description, language
- Cover image URL
- Duration (seconds)

### Rate Limits

**Configurable via environment**:
```bash
RATE_LIMIT_AUTH_WINDOW=600000   # 10 minutes
RATE_LIMIT_AUTH_MAX=40          # Max auth requests
```

No explicit rate limits for other endpoints - reasonable usage expected.

---

## 2. Mobile Client Research

### ShelfPlayer (Recommended Client)
- **GitHub**: https://github.com/rasmuslos/ShelfPlayer
- **Platform**: iOS/iPadOS 18+
- **Language**: Swift 6
- **Stars**: 525+

**Sync Pattern**:
- ✅ Syncs to ABS server (not local cloud)
- ✅ Uses WebSocket for real-time updates
- ✅ Offline listening with "Sync Local Sessions" endpoint
- ✅ Automatic downloads for offline mode

**Why This Matters**: Progress syncs to ABS server, making it visible to our service.

### Plappa
- **GitHub**: https://github.com/LeoKlaus/plappa
- **Platform**: iOS/iPadOS
- **Stars**: 493+

**Sync Pattern**:
- ❌ Uses iCloud for progress sync (NOT ABS server)
- Limited offline sync to ABS

**Impact**: Progress won't sync while offline with this client.

### Official Audiobookshelf App
- **GitHub**: https://github.com/advplyr/audiobookshelf-app
- **Platform**: Android/iOS (beta)
- **Tech**: NuxtJS + Capacitor

**Sync Pattern**:
- ✅ WebSocket connection (Socket.io)
- ✅ Real-time progress updates
- ✅ REST API for operations

### Progress Update Patterns

**When do apps send updates?**
1. During playback: Every 10-30 seconds
2. State changes: Pause, stop, background
3. Reconnect: Batch sync offline sessions

**Detection Strategy**:
- No explicit "stopped listening" event
- Must infer from inactivity timeout
- Use `isFinished: true` flag for completion
- Implement pause detection with configurable threshold

---

## 3. StoryGraph Research (Why NOT Used)

### API Status
- ❌ **NO public API** for third-party integrations
- ❌ No OAuth or API tokens
- ❌ Requires web scraping with cookies

### Available Operations (Unofficial)
- Read-only access via scraping
- Cannot write: no book adding, no progress updates
- Fragile: breaks when site changes

### storygraph-api Library
- **Repo**: https://github.com/ym496/storygraph-api
- **Version**: 0.2.1 (March 2025)
- **Status**: ⚠️ Issue #4 - Getting 403 Forbidden errors

### Why StoryGraph is NOT Viable
1. ❌ No official write API
2. ❌ Anti-scraping measures (403 errors)
3. ❌ Limited audiobook support
4. ❌ Would require constant maintenance as site changes
5. ❌ No existing ABS integrations found

---

## 4. BookWyrm Research (Selected Platform)

### Overview
- **Type**: Federated social reading (ActivityPub)
- **License**: AGPL-3.0
- **Repository**: https://github.com/bookwyrm-social/bookwyrm
- **Instances**: 37+ public instances
- **Users**: 27,000+ across federation

### API Status

**CRITICAL CORRECTION**: BookWyrm does NOT use ActivityPub HTTP signatures for user actions.

**Correct Authentication**:
- **User Actions**: Django session-based authentication (cookies + CSRF tokens)
- **Federation**: ActivityPub with HTTP signatures (server-to-server only)

**This sync service acts as a USER, not a federated server.**

### User-Facing Endpoints (Form-Based)

**Search**:
```
GET /search.json?q={query}&type=book
```

**Book Details**:
```
GET /book/{id}
GET /book/{id}.json
GET /isbn/{isbn}.json
```

**Reading Status** (Form POST with CSRF):
```
POST /reading-status/start/{book_id}   # Start reading OR update progress
POST /reading-status/finish/{book_id}  # Finish reading
POST /reading-status/stop/{book_id}    # Stop reading (DNF)
```

**IMPORTANT**: There is NO separate `/reading-status/update` endpoint. Use `/start` with progress parameter to update.

**Required Headers**:
```python
{
    'Content-Type': 'application/x-www-form-urlencoded',
    'Referer': 'https://bookwyrm.social'  # Required for Django CSRF
}
```

**Form Data (Start Reading)**:
```python
{
    'csrfmiddlewaretoken': csrf_token,
}
```

**Form Data (Update Progress)**:
```python
{
    'csrfmiddlewaretoken': csrf_token,
    'progress': '25',         # 0-100
    'progress_mode': 'PCT',   # Percentage mode
}
```

**Form Data (Finish)**:
```python
{
    'csrfmiddlewaretoken': csrf_token,
}
```

### Authentication Flow

**Correct Implementation**:
```python
import requests

# Step 1: Create session
session = requests.Session()

# Step 2: GET login page to obtain CSRF token
login_page = session.get('https://bookwyrm.example.com/login')
csrf_token = session.cookies.get('csrftoken')

# Step 3: POST login credentials
login_data = {
    'username': 'your_username',
    'password': 'your_password',
    'csrfmiddlewaretoken': csrf_token
}
response = session.post(
    'https://bookwyrm.example.com/login',
    data=login_data
)

# Step 4: Store session for reuse
# Session cookies (sessionid, csrftoken) are now in session.cookies

# Step 5: Use session for subsequent requests
csrf_token = session.cookies.get('csrftoken')

# Start reading (add to shelf)
session.post(
    f'https://bookwyrm.example.com/reading-status/start/{book_id}',
    data={'csrfmiddlewaretoken': csrf_token},
    headers={'Referer': 'https://bookwyrm.example.com'}
)

# Update progress
session.post(
    f'https://bookwyrm.example.com/reading-status/start/{book_id}',
    data={
        'csrfmiddlewaretoken': csrf_token,
        'progress': '25',
        'progress_mode': 'PCT'
    },
    headers={'Referer': 'https://bookwyrm.example.com'}
)

# Mark finished
session.post(
    f'https://bookwyrm.example.com/reading-status/finish/{book_id}',
    data={'csrfmiddlewaretoken': csrf_token},
    headers={'Referer': 'https://bookwyrm.example.com'}
)
```

### Book Data Structure

**Work (Abstract Book)**:
```json
{
  "id": "https://bookwyrm.social/book/5988",
  "type": "Work",
  "title": "Piranesi",
  "authors": ["https://bookwyrm.social/author/417"],
  "openlibrary_key": "OL20893680W",
  "editions": ["https://bookwyrm.social/book/5989"]
}
```

**Edition (Specific Copy)**:
```json
{
  "id": "https://bookwyrm.social/book/5989",
  "type": "Edition",
  "title": "Piranesi",
  "isbn_10": "1526622424",
  "isbn_13": "9781526622426",
  "asin": null,
  "pages": 272,
  "physical_format": null,
  "publishers": ["Bloomsbury Publishing Plc"],
  "work": "https://bookwyrm.social/book/5988"
}
```

### Progress Tracking

**Form Fields for Progress Update**:
```python
{
    'book': book_id,
    'progress': 50,                    # Integer 0-100
    'progress_mode': 'PG',             # 'PG' = pages, 'PCT' = percentage
    'csrfmiddlewaretoken': csrf_token
}
```

**Progress Modes**:
- `PG`: Page number (e.g., page 150 of 300)
- `PCT`: Percentage (e.g., 50%)

**For Audiobooks**: Use `PCT` mode with time-to-percentage conversion.

### Audiobook Support
- ✅ Full support through ActivityPub
- ✅ "Audiobooks are books" philosophy
- ✅ Instances like https://outside.ofa.dog/ specifically support audiobooks
- Physical format field can track "audiobook"

### Self-Hosting
- ✅ Excellent Docker Compose setup
- ✅ Complete documentation: https://docs.joinbookwyrm.com/install-prod.html
- ✅ Automated backups included
- ✅ Full data control

---

## 5. Platform Comparison

| Feature | StoryGraph | BookWyrm | Open Library |
|---------|-----------|----------|--------------|
| **Public API** | ❌ No | ✅ Yes (web forms) | ✅ Yes (REST) |
| **Authentication** | ❌ Scraping only | ✅ Session-based | ✅ API keys |
| **Write Access** | ❌ No | ✅ Yes | ✅ Limited |
| **Self-hostable** | ❌ No | ✅ Yes | ❌ No |
| **Privacy** | Good | Excellent | Good |
| **Audiobooks** | Limited | Full | Limited |
| **Data Ownership** | External | You own it | External |
| **Integration Effort** | Very High | Medium | Low |
| **Maintenance** | High (breaks) | Low | Low |

**Winner**: BookWyrm - Best balance of features, privacy, and maintainability.

---

## 6. Technical Requirements

### System Requirements

**Minimum**:
- CPU: 1 core
- RAM: 512MB
- Storage: 5GB
- Python: 3.11+
- Docker: 20.10+

**Recommended**:
- CPU: 2 cores
- RAM: 1GB
- Storage: 10GB
- OS: Ubuntu 22.04 LTS or Debian 12

### Network Requirements

**Audiobookshelf**:
- HTTP or HTTPS endpoint
- WebSocket support required
- Port: 8080 (default, configurable)

**BookWyrm**:
- HTTPS required for federation (optional for private use)
- Port: 443 (standard HTTPS)
- Valid SSL certificate (Let's Encrypt)

**Sync Service**:
- HTTP (internal network)
- Port: 8000 (default)
- Optional: Expose for web UI

### Software Stack

| Layer | Technology | Version | Purpose |
|-------|-----------|---------|---------|
| **Language** | Python | 3.11+ | Core language |
| **Framework** | FastAPI | 0.104+ | Web framework |
| **WebSocket** | python-socketio | 5.10+ | ABS client |
| **HTTP** | aiohttp | 3.9+ | Async requests |
| **Database** | SQLAlchemy | 2.0+ | ORM |
| **SQLite** | sqlite3 | Built-in | Database |
| **Validation** | Pydantic | 2.5+ | Data validation |
| **Encryption** | cryptography | 41.0+ | Encrypt secrets |
| **Config** | python-dotenv | 1.0+ | Environment |
| **Container** | Docker Compose | 2.20+ | Deployment |

---

## 7. Key Research Findings

### Finding 1: BookWyrm Auth is Session-Based
**Impact**: Complete rewrite of authentication layer needed. HTTP signatures are NOT used for user actions.

### Finding 2: Multi-User Required
**Impact**: Database schema must support multiple users from day one to avoid painful migration later.

### Finding 3: Pause Detection is Complex
**Impact**: No single event indicates "user stopped listening". Must use multiple signals:
- Inactivity timeout (2 minutes recommended)
- Progress delta (sync every 5%)
- Explicit pause events (if available)
- Minimum sync interval (60 seconds)

### Finding 4: Book Matching Needs High Thresholds
**Impact**: 70% confidence causes false positives. Raise to 90%+ for auto-add, 80-89% for manual review.

### Finding 5: Rate Limiting Required
**Impact**: Must implement request throttling to avoid spamming BookWyrm and triggering rate limits.

---

## 8. Security Considerations

### Secrets Storage
- Passwords must be encrypted (Fernet)
- Session cookies must be encrypted
- Store encryption key in environment variable
- Never commit secrets to git

### HTTPS Requirements
- BookWyrm federation requires HTTPS
- Use Let's Encrypt for free SSL
- Configure automatic renewal

### CSRF Protection
- Extract CSRF token from cookies
- Include in all POST requests
- Handle token refresh

### Session Management
- Detect session expiration
- Automatic re-login
- Secure cookie storage

---

## References

### Official Documentation
- Audiobookshelf API: https://api.audiobookshelf.org/
- BookWyrm Docs: https://docs.joinbookwyrm.com/
- ActivityPub Spec: https://www.w3.org/TR/activitypub/
- Socket.IO: https://socket.io/docs/

### GitHub Repositories
- Audiobookshelf: https://github.com/advplyr/audiobookshelf
- BookWyrm: https://github.com/bookwyrm-social/bookwyrm
- ShelfPlayer: https://github.com/rasmuslos/ShelfPlayer
- Plappa: https://github.com/LeoKlaus/plappa

### Python Libraries
- FastAPI: https://fastapi.tiangolo.com/
- python-socketio: https://python-socketio.readthedocs.io/
- SQLAlchemy: https://www.sqlalchemy.org/
- aiohttp: https://docs.aiohttp.org/
- cryptography: https://cryptography.io/

---

**Research Status**: ✅ Complete - Ready for implementation

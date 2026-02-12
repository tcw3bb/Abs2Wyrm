# Audiobookshelf to BookWyrm Integration - Complete Implementation Plan

**Project**: Audiobookshelf to BookWyrm Automatic Synchronization  
**Version**: 1.0  
**Date**: February 8, 2026  
**Status**: Planning Phase

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Research Findings](#research-findings)
3. [System Architecture](#system-architecture)
4. [Technical Requirements](#technical-requirements)
5. [Implementation Plan](#implementation-plan)
6. [File Structure](#file-structure)
7. [Detailed Component Specifications](#detailed-component-specifications)
8. [Integration Flow](#integration-flow)
9. [Testing Strategy](#testing-strategy)
10. [Deployment Guide](#deployment-guide)
11. [Challenges & Solutions](#challenges--solutions)
12. [Future Enhancements](#future-enhancements)
13. [References](#references)

---

## Executive Summary

This project implements an automated synchronization service between Audiobookshelf (self-hosted audiobook server) and BookWyrm (federated social reading platform). The integration:

- **Monitors Audiobookshelf** for reading progress via WebSocket
- **Automatically adds books** to BookWyrm when you start listening
- **Syncs progress** when you pause or complete listening
- **Self-hosted** on your home network (privacy-focused)
- **Fully automated** with no manual intervention required

**Key Benefits**:
- Privacy-first: Self-hosted, no third-party data storage
- Automated: Books and progress sync automatically
- Flexible: Docker-based deployment, runs alongside Audiobookshelf
- Reliable: Uses real-time WebSocket for minimal latency

---

## Research Findings

### 1. Audiobookshelf API Capabilities

#### API Documentation
- **URL**: https://api.audiobookshelf.org/ (Note: Documented as out-of-date but comprehensive)
- **License**: GPL-3.0
- **Repository**: https://github.com/advplyr/audiobookshelf
- **Status**: Active (v2.32.1 released December 2025)

#### Authentication
- **Primary Method**: Bearer Token (JWT)
  - Header format: `Authorization: Bearer <token>`
  - Optional GET parameter: `?token=<token>`
- **OAuth2 Support**: Full OAuth2 flow with PKCE
- **Login Endpoint**: `/login` returns user data with embedded token
- **Token Source**: Config → Users page (admin) or login API response

#### Key API Endpoints

**Libraries & Items**:
```
GET /api/libraries              # Get all libraries
GET /api/libraries/{id}/items   # Get library items
GET /api/items/{id}             # Get specific library item
```

**Media Progress**:
```
GET /api/me/progress/{id}       # Get media progress for an item
POST /api/me/progress/batch     # Batch create/update media progress
POST /api/me/progress           # Create/update single media progress
GET /api/me/items-in-progress   # Get items currently in progress
```

**Sessions**:
```
GET /api/me/listening-sessions     # Get user's listening sessions
POST /api/sessions/local           # Sync local session
POST /api/sessions/{id}/close      # Close a session
```

#### Progress Data Structure
```json
{
  "id": "li_bufnnmp4y5o2gbbxfm-ep_lh6ko39pumnrma3dhv",
  "libraryItemId": "li_bufnnmp4y5o2gbbxfm",
  "episodeId": "ep_lh6ko39pumnrma3dhv",
  "duration": 1454.18449,
  "progress": 0.434998929881311,      // 0-1 float
  "currentTime": 632.568697,         // seconds into audio
  "isFinished": false,
  "hideFromContinueListening": false,
  "lastUpdate": 1668586015691,       // timestamp
  "startedAt": 1668120083771,
  "finishedAt": null
}
```

#### WebSocket System
- **Protocol**: Socket.IO
- **Path**: `/socket.io`
- **Transports**: WebSockets only (no polling upgrade)
- **Authentication**: Bearer token via Socket.IO auth

**Key WebSocket Events**:
- `user_media_progress_updated` - Fired when progress changes from any device
- `user_item_progress_updated` - Alternative progress update event
- `auth` - Authentication event to link socket to user

**Note**: The API documentation states it's "out-of-date and no longer maintained". OpenAPI docs are planned for the future.

#### Rate Limits
- Configurable via environment variables:
  ```
  RATE_LIMIT_AUTH_WINDOW=600000      # 10 minutes (default)
  RATE_LIMIT_AUTH_MAX=40             # Max auth requests per window
  ```
- No explicit rate limits documented for other API endpoints
- Reasonable usage patterns expected

#### Image Formats
ABS metadata includes:
- Title, subtitle, author
- Narrator, series, genres
- Published year, publisher
- **ISBN** (for matching)
- **ASIN** (for matching)
- Description, language
- Cover image URL

### 2. Mobile Client Research (Plappa & ShelfPlayer)

#### Plappa App
- **GitHub**: https://github.com/LeoKlaus/plappa
- **Platform**: iOS/iPadOS
- **Language**: Swift/SwiftUI
- **Stars**: 493, actively maintained
- **Sync Pattern**:
  - Uses ABS REST API for data operations
  - Uses **iCloud for progress synchronization** (NOT ABS server)
  - Offline listening supported with local downloads
  - Issues reported with offline playback requiring app restart
- **Impact**: Progress won't sync to ABS server while offline

#### ShelfPlayer App
- **GitHub**: https://github.com/rasmuslos/ShelfPlayer
- **Platform**: iOS/iPadOS
- **Language**: Swift 6 (iOS 18+)
- **StarS**: 525, very actively maintained
- **Sync Pattern**:
  - Uses ABS REST API
  - Uses **ABS server for progress sync** (not local cloud sync)
  - WebSocket connection for real-time updates
  - Offline listening supported with automatic downloads
  - Uses ABS "Sync Local Sessions" endpoint for offline listening
- **Issues**: Multiple open issues about progress sync problems with offline playback
- **Impact**: Best client for this integration (syncs to ABS server)

#### Official Audiobookshelf Mobile App
- **GitHub**: https://github.com/advplyr/audiobookshelf-app
- **Platform**: Android/iOS (beta)
- **Tech Stack**: NuxtJS + Capacitor, Vue.js, Kotlin, Swift
- **Sync Pattern**:
  - WebSocket connection using Socket.io
  - REST API for explicit operations
  - Real-time progress updates
- **Socket Configuration**:
  ```javascript
  {
    transports: ['websocket'],
    upgrade: false,
    path: `${serverPath}/socket.io`,
    reconnectionDelayMax: 15000
  }
  ```

#### Progress Update Patterns

**When do apps send progress updates?**
1. **During playback**: Periodic updates (every 10-30 seconds based on common patterns)
2. **On state changes**: When audio pauses, stops, or app backgrounds
3. **On network reconnect**: Batch sync offline sessions

**Progress tracking**:
- All apps save progress locally first
- Sync to server in batches or periodically
- Offline: accumulate locally, sync when connectivity restored

**Detection of "Stopped Listening"**:
- No explicit "user stopped listening" event from ABS server
- Must infer from inactivity in progress updates
- Check if `isFinished: true` flag appears
- Use timeout-based detection (no updates for X minutes)

### 3. StoryGraph Research (Why Not Used)

#### API Status
- **NO official public API exists** for third-party integrations
- No documented OAuth/API system for writes
- Requires **cookie-based authentication** (browser dev tools)
- Session management via web scraping

#### Available Operations (Unofficial Scraping)
- Fetch book details by ID
- Search for books
- Get user reading lists (public profiles only)
- **NO write operations**: Cannot add books or update progress

#### storygraph-api Library
- **Repository**: https://github.com/ym496/storygraph-api
- **Language**: Python 3.10+
- **Latest Version**: 0.2.1 (March 17, 2025)
- **License**: MIT
- **Features**: Read-only operations only
- **Dependencies**: requests, beautifulsoup4, selenium

#### Critical Issue
- **Open Issue #4** (May 4, 2025): "Books API not working? Scraper getting 403 Forbidden"
- StoryGraph implementing anti-scraping measures
- Web scraping is fragile and will break frequently

#### Why Not StoryGraph
1. No official API for writes
2. Unofficial scraping getting 403 errors
3. Doesn't support audiobooks natively
4. Would require fragile scraping implementation
5. No existing ABS-StoryGraph integrations

### 4. BookWyrm Research (Selected Alternative)

#### BookWyrm Overview
- **Type**: Federated social reading platform (ActivityPub-based)
- **License**: AGPL-3.0
- **Repository**: https://github.com/bookwyrm-social/bookwyrm
- **Documentation**: https://docs.joinbookwyrm.com/
- **Instances**: 37+ public instances available
- **Users**: 27,000+ across all instances

#### API Status
**Note**: BookWyrm does NOT have a traditional REST API with API tokens. It uses the **ActivityPub federation protocol** for all write operations.

#### ActivityPub API Endpoints

**User Authentication & Discovery**:
```
GET /.well-known/webfinger?resource=acct:username@domain
GET /user/username.json
GET /user/{username}/outbox
POST /user/{username}/inbox
```

**Book Search & Discovery**:
```
GET /search.json?q={search_term}&type=book
GET /book/{book_id}
GET /book/{book_id}.json
GET /isbn/{isbn}
GET /isbn/{isbn}.json
GET /author/{author_id}
```

**Reading Status Management**:
```
POST /reading-status/want/{book_id}      # Add to to-read
POST /reading-status/start/{book_id}     # Start reading
POST /reading-status/finish/{book_id}    # Finish reading
POST /reading-status/stop/{book_id}      # Stop reading (DNF)
POST /reading-status/update/{book_id}    # Update progress
POST /create-readthrough/                # Track reading session
```

**Shelf Management**:
```
GET /user/{username}/books
GET /user/{username}/shelf/{shelf_identifier}
GET /user/{username}/shelf/{shelf_identifier}.json
POST /shelve
POST /unshelve
```

#### Authentication: HTTP Signatures

All POST requests to BookWyrm MUST be signed with HTTP signatures (ActivityPub standard):

**Required Headers**:
```
Host: example.com
Date: Tue, 07 Jan 2025 12:00:00 GMT
Content-Type: application/activity+json
Digest: SHA-256=...
Signature: keyId="https://example.com/user/username/#main-key",algorithm="rsa-sha256",headers="(request-target) date host digest",signature="..."
```

**Signature String Format**:
```
(request-target): post /inbox
date: Tue, 07 Jan 2025 12:00:00 GMT
host: bookwyrm.social
digest: SHA-256=...
```

#### Book Data Structure

**Work (Abstract Book)**:
```json
{
  "id": "https://bookwyrm.social/book/5988",
  "type": "Work",
  "authors": ["https://bookwyrm.social/author/417"],
  "title": "Piranesi",
  "subtitle": null,
  "description": "**From the *New York Times*...**",
  "languages": [],
  "series": null,
  "subjects": ["English literature"],
  "openlibrary_key": "OL20893680W",
  "edition": ["https://bookwyrm.social/book/5989"],
  "@context": "https://www.w3.org/ns/activitystreams"
}
```

**Edition (Specific Physical Copy)**:
```json
{
  "id": "https://bookwyrm.social/book/5989",
  "type": "Edition",
  "authors": ["https://bookwyrm.social/author/417"],
  "title": "Piranesi",
  "published_date": "2020-09-15T00:00:00+00:00",
  "description": "Piranesi's house is no ordinary building...",
  "languages": ["English"],
  "openlibrary_key": "OL29486417M",
  "isbn_10": "1526622424",
  "isbn_13": "9781526622426",
  "asin": null,
  "pages": 272,
  "physical_format": null,
  "publishers": ["Bloomsbury Publishing Plc"],
  "work": "https://bookwyrm.social/book/5988",
  "@context": "https://www.w3.org/ns/activitystreams"
}
```

#### Reading Progress Tracking

BookWyrm tracks progress through **Comments with reading status**:

```json
{
  "id": "https://example.net/user/library_lurker/comment/9",
  "type": "Comment",
  "content": "<p>This is a very enjoyable book so far.</p>",
  "inReplyToBook": "https://example.net/book/1",
  "readingStatus": "reading",
  "progress": 25,
  "progressMode": "PG",  // "PG" = Page, "PGP" = Percentage
  "@context": "https://www.w3.org/ns/activitystreams"
}
```

**Progress Modes**:
- **PG**: Page number (e.g., page 50 of 200)
- **PGP**: Percentage (e.g., 25% complete)

**Important**: Does NOT support time-based audiobook progress natively. Must convert time to percentage.

#### Audiobook Support
- Full support through ActivityPub federation
- "Audiobooks are books" explicitly supported on many instances
- Instance: https://outside.ofa.dog/ specifically supports audiobooks
- No dedicated audiobook format field (track via ASIN or physical_format)

#### Self-Hosting
- Excellent Docker Compose deployment
- Documentation: https://docs.joinbookwyrm.com/install-prod.html
- Daily backups included
- Full control of data and configuration

#### Why BookWyrm Over StoryGraph

| Feature | StoryGraph | BookWyrm |
|---------|-----------|----------|
| API | ❌ No public API (scraping only) | ✅ ActivityPub standard API |
| Authentication | ❌ Cookie-based scraping | ✅ HTTP signatures (secure) |
| Self-hostable | ❌ No | ✅ Yes (Docker) |
| Privacy | Good (closed source) | Excellent (AGPL-3.0, self-hosted) |
| Audiobooks | Limited | Full support |
| Integration | Fragile scraping | Robust federation |
| Data Ownership | Stored externally | You own your data |

### 5. Comparison with Other Reading Trackers

| App Name | Has API? | Self-hostable? | Audiobook Support | Privacy | Recommendation |
|----------|----------|----------------|-------------------|---------|----------------|
| **BookWyrm** | Yes (ActivityPub) | Yes (Docker) | Yes | ⭐⭐⭐⭐⭐ Excellent | **Top Pick** |
| Open Library | Yes (REST) | No | Limited | ⭐⭐⭐⭐ Good Backup option |
| Calibre | Yes (HTTP) | Yes | Full | ⭐⭐⭐⭐⭐ Excellent (local only) |
| LibraryThing | Unknown | No | Unknown | ⭐⭐⭐ Fair | Not recommended |
| StoryGraph | No | No | Limited | ⭐⭐⭐⭐ Good | No API |

---

## System Architecture

### Architecture Diagram

```
┌─────────────────────┐       WebSocket        ┌──────────────────────────┐
│  Audiobookshelf     │◄──────────────────────┤                          │
│  (home network)     │    progress updates    │                          │
│  - Port: 8080       │                        │  Docker Container        │
│  - Protocol: HTTP   │                        │  audiobookshelf-bookwyrm │
└─────────────────────┘                        │  -sync                   │
                                                │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  Python Service     │ │
┌────────────────────┐      ActivityPub       │  │  (FastAPI)          │ │
│  BookWyrm Instance │◄──────────────────────┤  │  - ABS WebSocket    │ │
│  (your server)     │   HTTP signatures      │  │  - BookWyrm HTTP    │ │
│  - Domain: custom  │                        │  │  - Book Matcher     │ │
│  - Protocol: HTTPS │                        │  │  - Progress Syncer  │ │
└────────────────────┘                        │  └────────────────────┘ │
                                                │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  SQLite Database   │ │
                                                │  │  - Book mappings   │ │
                                                │  │  - Sync state      │ │
                                                │  │  - Audit logs      │ │
                                                │  └────────────────────┘ │
                                                │                          │
                                                │  ┌────────────────────┐ │
                                                │  │  Logs              │ │
                                                │  │  - Activity logs    │ │
                                                │  │  - Error logs       │ │
                                                │  └────────────────────┘ │
                                                └──────────────────────────┘

Home Network:
  - Audiobookshelf       : 192.168.1.100:8080
  - Sync Service         : 192.168.1.100:8000
  - BookWyrm (optional)  : 192.168.1.100:4000

Internet (BookWyrm):
  - bookwyrm.your-domain.com (HTTPS required for ActivityPub)
```

### Data Flow

```
1. User starts listening in ShelfPlayer app
   ↓
2. ShelfPlayer sends progress to ABS (every 10-30s)
   ↓
3. ABS emits WebSocket event: user_media_progress_updated
   ↓
4. Sync Service receives WebSocket event
   ↓
5. Pause Detector checks for inactivity (if configured)
   ↓
6a. New book detected?
    → Book Matcher searches BookWyrm
    → Returns match (BookWyrm book_id)
    → Save mapping to database
    → Add to BookWyrm "reading" shelf
    ↓
6b. Existing book detected?
    → Load mapping from database
    ↓
7. Progress Syncer calculates percentage
   → percentage = current_time / total_duration * 100
   ↓
8. Send ActivityPub POST request to BookWyrm
   → Create Comment activity with progress
   → Sign with HTTP signature
   → POST to user's inbox
   ↓
9. BookWyrm processes activity
   → Updates reading progress
   → Shows progress in user's profile
   ↓
10. Database updated with sync status
    → last_synced_progress, last_synced_at
```

### Component Responsibilities

| Component | Responsibility |
|-----------|----------------|
| **AudiobookshelfClient** | WebSocket connection, event listening, progress extraction |
| **BookWyrmClient** | HTTP signature generation, ActivityPub message creation, API calls |
| **BookMatcher** | Multi-strategy book matching (ISBN → ASIN → Title+Author) |
| **ProgressSyncer** | Coordinate sync operations, handle auto-add, update progress |
| **PauseDetector** | Track activity timestamps, detect pause/completion |
| **Database** | Book mappings, sync state, audit logs |
| **Logging** | Activity logging, error tracking, debugging |

---

## Technical Requirements

### System Requirements

**Minimum**:
- CPU: 1 core
- RAM: 512MB
- Storage: 5GB (SQLite + logs)
- Python: 3.11+
- Docker: 20.10+

**Recommended**:
- CPU: 2 cores
- RAM: 1GB
- Storage: 10GB
- Ubuntu 22.04 LTS or Debian 12

### Network Requirements

- **ABS Server**: HTTP (or HTTPS if reverse proxy configured)
  - Port: 8080 (default)
  - WebSocket support required
- **BookWyrm**: HTTPS (required for ActivityPub federation)
  - Port: 443 (standard)
  - Valid SSL certificate required
- **Sync Service**: HTTP (internal network)
  - Port: 8000
  - No external access needed (optional admin UI)

### Software Stack

| Layer | Technology | Version | Purpose |
|-------|-----------|---------|---------|
| **Application** | Python | 3.11+ | Core language |
| **Framework** | FastAPI | 0.104+ | Web framework (async support) |
| **WebSocket** | python-socketio | 5.10+ | ABS WebSocket client |
| **HTTP Client** | aiohttp | 3.9+ | Async HTTP requests |
| **Cryptography** | cryptography | 41.0+ | RSA signatures |
| **Database** | SQLAlchemy | 2.0+ | ORM |
| **SQLite** | sqlite3 | Built-in | Database |
| **Validation** | Pydantic | 2.5+ | Data validation |
| **Environment** | python-dotenv | 1.0+ | Environment config |
| **Orchestration** | Docker Compose | 2.20+ | Container deployment |

### External Dependencies

**Audiobookshelf**:
- HTTPS or HTTP endpoint
- Admin user credentials
- WebSocket accessible on configured port

**BookWyrm**:
- HTTPS domain (required for ActivityPub)
- User account credentials
- RSA private key for HTTP signatures (must be generated per BookWyrm user)

---

## Implementation Plan

### Phase 1: Core Infrastructure (Week 1)

**Goal**: Setup project structure, configuration, and database

#### Tasks
1. Create project directory structure
2. Setup Python virtual environment
3. Create `pyproject.toml` with dependencies
4. Define Pydantic `Settings` class for configuration
5. Setup Dockerfile and docker-compose.yml
6. Create SQLAlchemy models (BookMapping, SyncState, SyncLog)
7. Implement database session manager
8. Create FastAPI application skeleton
9. Implement health check endpoint (`/health`)
10. Implement status endpoint (`/status`)
11. Setup logging configuration
12. Create `.env.example` template

#### Deliverables
- Project file structure
- Docker setup files
- Database schema
- Configuration system
- Basic FastAPI application

**Acceptance Criteria**:
- Docker container builds successfully
- Application starts without errors
- Health endpoint returns `{"status": "healthy"}`
- Database tables created on startup
- Logging output visible in console

---

### Phase 2: ABS WebSocket Client (Week 2)

**Goal**: Implement Audiobookshelf WebSocket client for real-time progress monitoring

#### Tasks
1. Install and configure python-socketio
2. Implement login function to get JWT token
3. Implement WebSocket connection handler
4. Set up event listener for `user_media_progress_updated`
5. Parse progress update messages
6. Track last activity timestamps per book
7. Implement reconnection logic with exponential backoff
8. Handle connection errors gracefully
9. Create timeout handler for stalled connections
10. Add unit tests for WebSocket client

#### Technical Details

**WebSocket Connection**:
```python
import socketio

sio = socketio.Client(logger=True, engineio_logger=False)

sio.connect(
    abs_url.replace('http://', 'ws://'),
    transports=['websocket'],
    auth={'token': jwt_token}
)

sio.on('user_media_progress_updated', handle_progress_update)
```

**Progress Event Handling**:
```python
{
  "libraryItemId": "li_bufnnmp4y5o2gbbxfm",
  "progress": 0.434998929881311,
  "currentTime": 632.568697,
  "duration": 1454.18449,
  "isFinished": false,
  "lastUpdate": 1668586015691
}
```

**Reconnection Strategy**:
- Exponential backoff: 1s, 2s, 4s, 8s, 16s (max)
- Max 10 retry attempts before giving up
- Log all reconnection attempts

#### Deliverables
- `AudiobookshelfClient` class
- WebSocket event handlers
- Reconnection logic
- Unit tests

**Acceptance Criteria**:
- Successfully connect to ABS WebSocket
- Receive progress events in real-time
- Parse progress data correctly
- Reconnect automatically on disconnect
- Handle authentication failures

---

### Phase 3: HTTP Signature Implementation (Week 2)

**Goal**: Implement RSA-SHA256 HTTP signature signing for BookWyrm authentication

#### Tasks
1. Study ActivityPub HTTP Signature specification
2. Implement signature string formatting
3. Implement RSA-SHA256 signing using cryptography library
4. Implement digest generation (SHA-256)
5. Add required headers (Date, Digest, Signature)
6. Create test vectors for validation
7. Write unit tests for all functions

#### Technical Details

**HTTP Signature Format**:
```
Signature: keyId="https://bookwyrm.social/user/username/#main-key",
           algorithm="rsa-sha256",
           headers="(request-target) date host digest",
           signature="..."
```

**Signature String**:
```
(request-target): post /inbox
date: Tue, 07 Jan 2025 12:00:00 GMT
host: bookwyrm.social
digest: SHA-256=abc123...
```

**Implementation Sketch**:
```python
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
import base64

class HTTPSignatureSigner:
    def sign_request(self, method: str, url: str, headers: dict, body: str):
        # 1. Generate digest
        digest = self._create_digest(body)

        # 2. Create signature string
        sig_string = self._create_signature_string(method, url, headers, digest)

        # 3. Sign with private key
        signature = self.private_key.sign(
            sig_string.encode(),
            padding.PKCS1v15(),
            hashes.SHA256()
        )

        # 4. Format signature header
        sig_header = self._format_signature(signature)

        # 5. Add headers
        headers['Digest'] = digest
        headers['Signature'] = sig_header
        headers['Date'] = time.strftime('%a, %d %b %Y %H:%M:%S GMT')

        return headers
```

#### Deliverables
- `HTTPSignatureSigner` class
- Unit tests with test vectors
- Documentation for key generation

**Acceptance Criteria**:
- Sign requests correctly according to specification
- Test vectors pass
- Works with BookWyrm instances
- Handles both GET and POST requests

---

### Phase 4: BookWyrm ActivityPub Client (Week 3)

**Goal**: Implement BookWyrm client with ActivityPub message creation and API calls

#### Tasks
1. Implement Webfinger discovery to find user ID
2. Implement book search (`/search.json`)
3. Implement book lookup by ISBN (`/isbn/{isbn}.json`)
4. Implement add to shelf endpoint
5. Implement ActivityPub `Comment` creation for progress updates
6. Integrate HTTP signature signer
7. Implement retry logic with exponential backoff
8. Add error handling for API failures
9. Write unit tests for each endpoint

#### Technical Details

**Webfinger Discovery**:
```python
async def discover_user(username: str, domain: str) -> str:
    url = f"https://{domain}/.well-known/webfinger"
    params = {'resource': f'acct:{username}@{domain}'}

    response = await http.get(url, params=params)
    data = response.json()

    # Extract links with rel="self"
    for link in data.get('links', []):
        if link.get('rel') == 'self':
            return link['href']
```

**Book Search**:
```python
async def search_book(title: str, author: str = None) -> List[Dict]:
    url = f"https://{domain}/search.json"
    params = {'q': f'"{title}"', 'type': 'book'}

    if author:
        params['q'] += f' "{author}"'

    response = await http.get(url, params=params)
    return response.json()
```

**Add to Shelf**:
```python
async def add_book_to_shelf(book_id: str, shelf: str):
    # Create ActivityPub Add activity
    activity = {
        "@context": "https://www.w3.org/ns/activitystreams",
        "type": "Create",
        "actor": self.user_id,
        "object": {
            "type": "Shelf",
            "id": f"{self.user_id}/books/{shelf}",
            "to": ["https://www.w3.org/ns/activitystreams#Public"],
        }
    }

    # Sign and send
    await self._send_activity(bookwyrm_inbox_url, activity)
```

**Update Progress**:
```python
async def update_reading_progress(book_id: str, progress_percent: int):
    # Create ActivityPub Comment with progress
    activity = {
        "@context": "https://www.w3.org/ns/activitystreams",
        "type": "Create",
        "actor": self.user_id,
        "object": {
            "type": "Comment",
            "attributedTo": self.user_id,
            "inReplyToBook": book_id,
            "readingStatus": "reading",
            "progress": progress_percent,
            "progressMode": "PGP",  # Percentage mode
            "content": f"<p>Progress: {progress_percent}%</p>",
            "to": ["https://www.w3.org/ns/activitystreams#Public"],
        }
    }

    # Sign and send to inbox
    await self._send_activity(f"{self.user_id}/inbox", activity)
```

#### Deliverables
- `BookWyrmClient` class
- Webfinger discovery
- Book search and lookup
- Shelf management
- Progress updates
- Unit tests

**Acceptance Criteria**:
- Successfully discover user via Webfinger
- Search books by title and author
- Look up books by ISBN
- Add books to shelves
- Update reading progress
- All requests properly signed with HTTP signatures

---

### Phase 5: Book Matching Logic (Week 3)

**Goal**: Implement intelligent book matching with fallback strategies

#### Tasks
1. Define matching strategies (ISBN, ASIN, Title+Author)
2. Implement book title and author normalization
3. Implement fuzzy string matching (Levenshtein or similar)
4. Implement multi-strategy matching with priorities
5. Add confidence scoring
6. Implement manual override capability
7. Add logging for debugging mismatches
8. Write unit tests for matching logic

#### Matching Strategy Priority

```
1. ISBN Match
   - Highest confidence (100%)
   - Direct lookup: GET /isbn/{isbn}.json

2. ASIN Match
   - High confidence (90%)
   - Search by ASIN in metadata
   - Verify title/author match

3. Title + Author Search
   - Medium confidence (70-80%)
   - Search: GET /search.json?q="Title" "Author"&type=book
   - Fuzzy match on results

4. Fallback to Manual
   - Log mismatch
   - Continue with sync but don't auto-add
   - User can manually add later
```

#### Implementation

```python
class BookMatcher:
    def __init__(self, abs_client: AudiobookshelfClient, bw_client: BookWyrmClient):
        self.abs_client = abs_client
        self.bw_client = bw_client

    async def match_book(self, abs_library_item_id: str) -> Optional[BookMapping]:
        # 1. Get ABS metadata
        abs_metadata = await self.abs_client.get_library_metadata(abs_library_item_id)

        # 2. Try ISBN match
        if abs_metadata.get('isbn'):
            bw_book = await self.bw_client.get_book_by_isbn(abs_metadata['isbn'])
            if bw_book:
                return self._create_mapping(abs_library_item_id, abs_metadata, bw_book, confidence=1.0)

        # 3. Try ASIN match
        if abs_metadata.get('asin'):
            bw_book = await self._match_by_asin(abs_metadata)
            if bw_book:
                return self._create_mapping(abs_library_item_id, abs_metadata, bw_book, confidence=0.9)

        # 4. Try title + author search
        search_results = await self.bw_client.search_book(
            abs_metadata['title'],
            abs_metadata.get('author_name')
        )

        # 5. Fuzzy match
        best_match = self._fuzzy_match(abs_metadata, search_results)
        if best_match:
            return self._create_mapping(abs_library_item_id, abs_metadata, best_match, confidence=0.8)

        # 6. No match found
        logging.warning(f"No match found for: {abs_metadata['title']} by {abs_metadata.get('author_name')}")
        return None

    def _fuzzy_match(self, abs_metadata: Dict, search_results: List[Dict]) -> Optional[Dict]:
        """
        Use fuzzy matching to find best book match
        Returns book if confidence > 0.7
        """
        from difflib import SequenceMatcher

        best_match = None
        best_score = 0

        for result in search_results:
            # Calculate similarity for title
            title_score = SequenceMatcher(
                None,
                self._normalize(abs_metadata['title']),
                self._normalize(result['title'])
            ).ratio()

            # Calculate similarity for author
            author_score = SequenceMatcher(
                None,
                self._normalize(abs_metadata.get('author_name', '')),
                self._normalize(result.get('author', ''))
            ).ratio()

            # Combined score (weight title higher)
            combined_score = (title_score * 0.7) + (author_score * 0.3)

            if combined_score > best_score and combined_score > 0.7:
                best_score = combined_score
                best_match = result

        return best_match

    def _normalize(self, text: str) -> str:
        """Normalize text for comparison"""
        return text.lower().strip().translate(str.maketrans('', '', string.punctuation))
```

#### Deliverables
- `BookMatcher` class
- Normalization utilities
- Fuzzy matching logic
- Confidence scoring
- Unit tests with test data

**Acceptance Criteria**:
- Successfully match books by ISBN
- Successfully match books by ASIN
- Successfully match books by title+author with fuzzy matching
- Confidence scores calculated correctly
- Logs mismatches for manual review

---

### Phase 6: Progress Sync Logic (Week 4)

**Goal**: Implement core synchronization logic for progress updates

#### Tasks
1. Implement PauseDetector class
2. Implement ProgressSyncer class
3. Add auto-add book logic
4. Implement progress conversion (time → percentage)
5. Handle start/finish events
6. Implement idempotency (avoid duplicate syncs)
7. Add error handling and retry logic
8. Update database sync state
9. Log all sync operations

#### Technical Details

**Pause Detection**:
```python
class PauseDetector:
    def __init__(self, pause_threshold_minutes: int = 5):
        self.pause_threshold_seconds = pause_threshold_minutes * 60
        self.last_activity: Dict[str, datetime] = {}

    def update_activity(self, library_item_id: str):
        """Record activity timestamp"""
        self.last_activity[library_item_id] = datetime.utcnow()

    def is_paused(self, library_item_id: str) -> bool:
        """Check if book is considered paused"""
        if library_item_id not in self.last_activity:
            return False

        last = self.last_activity[library_item_id]
        elapsed = (datetime.utcnow() - last).total_seconds()

        return elapsed >= self.pause_threshold_seconds
```

**Progress Conversion**:
```python
def time_to_percentage(current_time: float, duration: float) -> int:
    """Convert audio time progress to percentage"""
    if duration == 0:
        return 0

    percentage = (current_time / duration) * 100
    return min(max(int(percentage), 0), 100)  # Clamp to 0-100
```

**Progress Syncer**:
```python
class ProgressSyncer:
    def __init__(self, db_session, abs_client, bw_client, matcher, pause_detector):
        self.db = db_session
        self.abs_client = abs_client
        self.bw_client = bw_client
        self.matcher = matcher
        self.pause_detector = pause_detector

    async def handle_progress_update(self, abs_library_item_id: str, progress_data: Dict):
        """
        Handle progress update from ABS WebSocket
        progress_data: {progress: float, currentTime: float, duration: float, isFinished: bool}
        """

        # 1. Update activity tracker
        self.pause_detector.update_activity(abs_library_item_id)

        # 2. Check for existing mapping
        mapping = self.db.query(BookMapping).filter_by(
            abs_library_item_id=abs_library_item_id
        ).first()

        if not mapping:
            # Auto-add book if enabled
            if settings.AUTO_ADD_BOOKS:
                mapping = await self._auto_add_book(abs_library_item_id)
                if not mapping:
                    logging.warning(f"Could not match book: {abs_library_item_id}")
                    return
            else:
                logging.info(f"Book not mapped: {abs_library_item_id} (auto-add disabled)")
                return

        # 3. Calculate percentage
        percentage = time_to_percentage(
            progress_data['currentTime'],
            progress_data['duration']
        )

        # 4. Check if sync needed (pause or completion)
        should_sync = False

        if progress_data.get('isFinished') or progress_data['progress'] >= 1.0:
            # Book finished - sync immediately
            should_sync = True
            sync_type = 'completion'
        elif self.pause_detector.is_paused(abs_library_item_id):
            # User paused - sync progress
            should_sync = True
            sync_type = 'pause'
        else:
            # Still listening - don't sync yet
            sync_type = None

        # 5. Sync to BookWyrm if needed
        if should_sync:
            await self._sync_to_bookwyrm(mapping, percentage, sync_type)

    async def _auto_add_book(self, abs_library_item_id: str) -> Optional[BookMapping]:
        """Automatically add book to BookWyrm"""

        logging.info(f"Auto-adding book: {abs_library_item_id}")

        # 1. Match book
        mapping = await self.matcher.match_book(abs_library_item_id)
        if not mapping:
            return None

        # 2. Add to BookWyrm "reading" shelf
        success = await self.bw_client.add_book_to_shelf(
            mapping.bookwyrm_book_id,
            "reading"
        )

        if not success:
            logging.error(f"Failed to add to BookWyrm: {mapping.bookwyrm_title}")
            return None

        # 3. Save mapping to database
        self.db.add(mapping)
        self.db.commit()

        logging.info(f"Added to BookWyrm: {mapping.bookwyrm_title}")
        return mapping

    async def _sync_to_bookwyrm(self, mapping: BookMapping, percentage: int, sync_type: str):
        """Sync progress to BookWyrm"""

        try:
            # 1. Update progress
            await self.bw_client.update_reading_progress(
                mapping.bookwyrm_book_id,
                percentage
            )

            logging.info(f"Synced {mapping.abs_title}: {percentage}% ({sync_type})")

            # 2. Mark as finished if complete
            if percentage >= 100:
                await self.bw_client.mark_as_finished(mapping.bookwyrm_book_id)

            # 3. Update database
            sync_state = self._get_or_create_sync_state(mapping.abs_library_item_id)
            sync_state.last_synced_progress = percentage / 100.0
            sync_state.last_synced_at = datetime.utcnow()

            # 4. Log success
            self._log_sync Operation(mapping, percentage, sync_type, status='success')

            self.db.commit()

        except Exception as e:
            logging.error(f"Sync failed for {mapping.abs_title}: {e}")
            self._log_sync_operation(mapping, percentage, sync_type, status='failed', message=str(e))

    def _log_sync_operation(self, mapping: BookMapping, percentage: int, sync_type: str, status: str, message: str = None):
        """Log sync operation to database"""
        log = SyncLog(
            abs_library_item_id=mapping.abs_library_item_id,
            bookwyrm_book_id=mapping.bookwyrm_book_id,
            operation=sync_type,
            status=status,
            message=message
        )
        self.db.add(log)
```

#### Deliverables
- `PauseDetector` class
- `ProgressSyncer` class
- Auto-add logic
- Sync state management
- Error handling
- Unit tests

**Acceptance Criteria**:
- Successfully detect pause events
- Successfully detect completion events
- Auto-add books when enabled
- Sync progress correctly
- Handle errors gracefully
- Update database state

---

### Phase 7: BookWyrm Instance Setup (Week 5)

**Goal**: Deploy self-hosted BookWyrm instance

#### Tasks
1. Review BookWyrm Docker Compose documentation
2. Create `docker-compose.yml` for BookWyrm
3. Configure environment variables (`.env`)
4. Configure reverse proxy (Nginx) with SSL
5. Setup domain and DNS
6. Obtain SSL certificate (Let's Encrypt)
7. Test BookWyrm installation
8. Create admin user account
9. Generate RSA key pair for ActivityPub
10. Configure instance settings
11. Test federation with public instances

#### BookWyrm Docker Compose

```yaml
version: '3.8'

services:
  bookwyrm:
    image: ghcr.io/bookwyrm-social/bookwyrm:latest
    container_name: bookwyrm
    environment:
      - DOMAIN=bookwyrm.your-domain.com
      - PORT=8000
      - MEDIA_ROOT=/app/images
      - PGHOST=postgres
      - PGUSER=bookwyrm
      - PGPASSWORD=bookwyrm_password
      - PGDATABASE=bookwyrm
      - REDIS_HOST=redis
      - EMAIL_HOST=smtp.gmail.com
      - EMAIL_PORT=587
      - EMAIL_HOST_USER=your-email@gmail.com
      - EMAIL_HOST_PASSWORD=your-app-password
      - EMAIL_USE_TLS=true
      - SECRET_KEY=your-secret-key-here
      - DEBUG=false
    volumes:
      - ./data/images:/app/images
      - ./data/static:/app/static
    depends_on:
      - postgres
      - redis
    restart: unless-stopped

  postgres:
    image: postgres:15-alpine
    environment:
      - POSTGRES_USER=bookwyrm
      - POSTGRES_PASSWORD=bookwyrm_password
      - POSTGRES_DB=bookwyrm
    volumes:
      - ./data/postgres:/var/lib/postgresql/data
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    command: redis-server --appendonly yes
    volumes:
      - ./data/redis:/data
    restart: unless-stopped

  celery:
    build: .
    command: celery -A celerywyrm worker -l info
    environment:
      - REDIS_HOST=redis
      - POSTGRES_HOST=postgres
      - POSTGRES_USER=bookwyrm
      - POSTGRES_PASSWORD=bookwyrm_password
      - POSTGRES_DB=bookwyrm
      - SECRET_KEY=your-secret-key-here
    volumes:
      - ./data/images:/app/images
    depends_on:
      - bookwyrm
      - redis
      - postgres
    restart: unless-stopped

  celery_beat:
    build: .
    command: celery -A celerywyrm beat -l info
    environment:
      - REDIS_HOST=redis
      - POSTGRES_HOST=postgres
      - POSTGRES_USER=bookwyrm
      - POSTGRES_PASSWORD=bookwyrm_password
      - POSTGRES_DB=bookwyrm
      - SECRET_KEY=your-secret-key-here
    depends_on:
      - redis
      - postgres
    restart: unless-stopped
```

#### SSL Configuration (Nginx)

```nginx
server {
    listen 80;
    server_name bookwyrm.your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name bookwyrm.your-domain.com;

    ssl_certificate /etc/letsencrypt/live/bookwyrm.your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/bookwyrm.your-domain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    location / {
        proxy_pass http://bookwyrm:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

#### RSA Key Generation for ActivityPub

```bash
# Generate RSA key pair
openssl genrsa -out bookwyrm_private.pem 2048

# Extract public key
openssl rsa -in bookwyrm_private.pem -pubout -out bookwyrm_public.pem

# Add to environment
BOOKWYRM_PRIVATE_KEY=$(cat bookwyrm_private.pem)
BOOKWYRM_PUBLIC_KEY=$(cat bookwyrm_public.pem)
```

#### Deliverables
- BookWyrm Docker Compose setup
- Nginx reverse proxy configuration
- SSL certificate setup
- Admin user created
- RSA key pair generated
- Instance fully operational

**Acceptance Criteria**:
- BookWyrm accessible via HTTPS
- Admin user can log in
- Books can be added manually
- Federation works with public instances
- HTTPS valid for 90+ days

---

### Phase 8: Error Handling & Logging (Week 5)

**Goal**: Implement robust error handling and comprehensive logging

#### Tasks
1. Define error types for each component
2. Implement custom exception classes
3. Add retry logic with exponential backoff
4. Implement logging configuration
5. Add structured logging (JSON format)
6. Add log rotation
7. Implement error alerts (optional)
8. Add metrics collection (optional)
9. Write error handling tests

#### Error Types

```python
# src/audiobookshelf/exceptions.py
class AudiobookshelfError(Exception):
    """Base exception for ABS errors"""
    pass

class AuthenticationError(AudiobookshelfError):
    """Failed to authenticate with ABS"""
    pass

class WebSocketError(AudiobookshelfError):
    """WebSocket connection error"""
    pass

class RateLimitError(AudiobookshelfError):
    """Rate limit exceeded"""
    pass

# src/bookwyrm/exceptions.py
class BookWyrmError(Exception):
    """Base exception for BookWyrm errors"""
    pass

class HTTPSignatureError(BookWyrmError):
    """HTTP signature generation failed"""
    pass

class BookNotFoundError(BookWyrmError):
    """Book not found in BookWyrm"""
    pass

class FederationError(BookWyrmError):
    """ActivityPub federation error"""
    pass

# src/book_matcher/exceptions.py
class BookMatcherError(Exception):
    """Base exception for book matching errors"""
    pass

class NoMatchFoundError(BookMatcherError):
    """Could not find matching book"""
    pass

class LowConfidenceMatchError(BookMatcherError):
    """Match found but confidence too low"""
    pass
```

#### Retry Logic

```python
import asyncio
import logging
from typing import Callable, Any
from functools import wraps

class RetryError(Exception):
    """All retry attempts failed"""
    pass

async def retry_async(
    func: Callable,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_exponent: float = 2.0,
    exceptions: Tuple[Exception, ...] = (Exception,)
) -> Any:
    """
    Retry async function with exponential backoff

    Args:
        func: Async function to retry
        max_attempts: Maximum number of retry attempts
        base_delay: Initial delay in seconds
        max_delay: Maximum delay in_seconds
        backoff_exponent: Exponent for backoff calculation
        exceptions: Tuple of exceptions to catch and retry

    Returns:
        Result of successful function call

    Raises:
        RetryError: If all attempts fail
    """
    last_exception = None

    for attempt in range(max_attempts):
        try:
            return await func()
        except exceptions as e:
            last_exception = e
            logging.warning(
                f"Attempt {attempt + 1}/{max_attempts} failed: {e}. "
                f"Retrying in {base_delay * (backoff_exponent ** attempt)}s"
            )

            if attempt < max_attempts - 1:
                delay = min(base_delay * (backoff_exponent ** attempt), max_delay)
                await asyncio.sleep(delay)

    raise RetryError(f"All {max_attempts} attempts failed. Last error: {last_exception}")
```

#### Logging Configuration

```python
# src/utils/logger.py
import logging
import logging.handlers
from pathlib import Path
from src.config import Settings

def setup_logging(settings: Settings):
    """Configure logging for the application"""

    # Create logs directory
    log_path = Path(settings.LOG_PATH)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # Create logger
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper()))

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # File handler with rotation
    file_handler = logging.handlers.RotatingFileHandler(
        settings.LOG_PATH,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(file_format)
    logger.addHandler(file_handler)

    return logger
```

#### Deliverables
- Custom exception classes
- Retry logic implementation
- Logging configuration
- Error handling tests
- Documentation for error scenarios

**Acceptance Criteria**:
- All errors caught and logged
- Retry logic works correctly
- Logs are rotated properly
- Can track errors in database logs

---

### Phase 9: Testing (Week 6)

**Goal**: Comprehensive testing of all components

#### Tasks
1. Setup test environment
2. Mock ABS WebSocket server
3. Mock BookWyrm instance
4. Write unit tests for each component
5. Write integration tests
6. Write end-to-end tests
7. Test error scenarios
8. Test edge cases
9. Load testing (optional)
10. Create test data sets

#### Test Structure

```
tests/
├── conftest.py                  # Pytest fixtures
├── unit/
│   ├── test_audiobookshelf_client.py
│   ├── test_bookwyrm_client.py
│   ├── test_book_matcher.py
│   ├── test_progress_syncer.py
│   └── test_http_signer.py
├── integration/
│   ├── test_abs_integration.py
│   ├── test_bookwyrm_integration.py
│   └── test_full_sync_flow.py
└── e2e/
    └── test_end_to_end.py
```

#### Unit Tests

```python
# tests/unit/test_book_matcher.py
import pytest
from src.book_matcher.matcher import BookMatcher

@pytest.fixture
def mock_abs_client():
    """Mock Audiobookshelf client"""
    pass

@pytest.fixture
def mock_bw_client():
    """Mock BookWyrm client"""
    pass

@pytest.fixture
def matcher(mock_abs_client, mock_bw_client):
    """Create matcher instance"""
    return BookMatcher(mock_abs_client, mock_bw_client)

def test_match_by_isbn(matcher):
    """Test matching book by ISBN"""
    pass

def test_match_by_title_author(matcher):
    """Test matching book by title and author"""
    pass

def test_fuzzy_match(matcher):
    """Test fuzzy matching logic"""
    pass

def test_no_match_found(matcher):
    """Test behavior when no match found"""
    pass

def test_low_confidence_match(matcher):
    """Test behavior with low confidence match"""
    pass
```

#### Integration Tests

```python
# tests/integration/test_full_sync_flow.py
import pytest
from src.sync.progress_syncer import ProgressSyncer

@pytest.mark.asyncio
async def test_full_sync_flow(db_session, abs_client, bw_client, matcher):
    """Test complete sync flow from ABS event to BookWyrm update"""

    # Create progress syncer
    pause_detector = PauseDetector(pause_threshold_minutes=5)
    syncer = ProgressSyncer(db_session, abs_client, bw_client, matcher, pause_detector)

    # Simulate ABS progress event
    library_item_id = "li_test123"
    progress_data = {
        "libraryItemId": library_item_id,
        "progress": 0.5,
        "currentTime": 3600.0,
        "duration": 7200.0,
        "isFinished": False
    }

    # Handle progress update
    await syncer.handle_progress_update(library_item_id, progress_data)

    # Verify book was added to BookWyrm
    mapping = db_session.query(BookMapping).filter_by(
        abs_library_item_id=library_item_id
    ).first()

    assert mapping is not None
    assert mapping.bookwyrm_book_id == "bw_test123"

    # Verify progress was synced
    sync_state = db_session.query(SyncState).filter_by(
        abs_library_item_id=library_item_id
    ).first()

    assert sync_state.last_synced_progress == 0.5

    # Verify in BookWyrm
    bw_progress = await bw_client.get_reading_progress(mapping.bookwyrm_book_id)
    assert bw_progress["progress"] == 50
```

#### End-to-End Tests

```python
# tests/e2e/test_end_to_end.py
import pytest
import asyncio

@pytest.mark.e2e
@pytest.mark.asyncio
async def test_e2e_sync_with_real_servers():
    """Test with real ABS and BookWyrm servers"""

    # Initialize clients
    abs_client = AudiobookshelfClient(settings.ABS_URL, settings.ABS_USERNAME, settings.ABS_PASSWORD)
    await abs_client.connect()

    bw_client = BookWyrmClient(settings.BOOKWYRM_DOMAIN, settings.BOOKWYRM_USERNAME, settings.BOOKWYRM_PRIVATE_KEY)
    await bw_client.discover_user()

    # Setup syncer
    matcher = BookMatcher(abs_client, bw_client)
    pause_detector = PauseDetector(pause_threshold_minutes=5)
    syncer = ProgressSyncer(db_session, abs_client, bw_client, matcher, pause_detector)

    # Start listening to ABS
    events = []

    def on_progress(event):
        events.append(event)
        asyncio.create_task(syncer.handle_progress_update(event['libraryItemId'], event))

    abs_client.on_progress_update(on_progress)

    # Simulate user listening for 10 minutes
    await asyncio.sleep(600)

    # Verify sync occurred
    assert len(events) > 0
    assert db_session.query(BookMapping).count() > 0

    # Cleanup
    await abs_client.disconnect()
```

#### Deliverables
- Comprehensive test suite
- Test coverage report (>80%)
- Mock servers for testing
- Test documentation
- CI/CD pipeline for tests

**Acceptance Criteria**:
- All unit tests pass
- All integration tests pass
- E2E tests pass (if servers available)
- Test coverage >80%
- Mock servers work correctly

---

### Phase 10: Documentation (Week 7)

**Goal**: Complete documentation for users and developers

#### Tasks
1. Write README.md
2. Write installation guide
3. Write configuration guide
4. Write deployment guide
5. Write troubleshooting guide
6. Write API documentation
7. Write developer guide
8. Create architecture diagrams
9. Add code comments
10. Create example configurations

#### Documentation Structure

```
audiobookshelf-bookwyrm-sync/
├── README.md                        # Main project readme
├── docs/
│   ├── installation.md              # Installation steps
│   ├── configuration.md             # Configuration options
│   ├── deployment.md                # Deployment options
│   ├── troubleshooting.md           # Common issues
│   ├── api.md                       # API endpoints
│   ├── development.md               # Developer guide
│   ├── architecture.md              # Architecture details
│   └── contributing.md              # Contributing guidelines
├── examples/
│   ├── docker-compose.example.yml   # Example docker-compose
│   ├── nginx.conf.example           # Example Nginx config
│   └── .env.example                 # Example environment file
└── CONTRIBUTING.md                  # Contributing guide
```

#### README.md Template

```markdown
# Audiobookshelf to BookWyrm Sync

Automatically synchronize your audiobook reading progress from Audiobookshelf to BookWyrm.

## Features

- 🎧 Real-time progress monitoring via WebSocket
- 📚 Automatic book addition to BookWyrm
- 🔒 Self-hosted and privacy-focused
- 🐳 Docker-based deployment
- ⚡ Fast and reliable

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Audiobookshelf server running
- BookWyrm instance (or self-hosted)

### Installation

1. Clone the repository
2. Configure `.env` file
3. Run `docker-compose up -d`

See [Installation Guide](docs/installation.md) for detailed instructions.

## Configuration

Edit `.env` to configure:

```bash
ABS_URL=http://audiobookshelf:8080
ABS_USERNAME=your_username
ABS_PASSWORD=your_password

BOOKWYRM_DOMAIN=bookwyrm.your-domain.com
BOOKWYRM_USERNAME=your_username
BOOKWYRM_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----..."
```

See [Configuration Guide](docs/configuration.md) for all options.

## Usage

Start the sync service:

```bash
docker-compose up -d
```

Check status:

```bash
curl http://localhost:8000/status
```

View logs:

```bash
docker-compose logs -f sync-service
```

## Troubleshooting

See [Troubleshooting Guide](docs/troubleshooting.md).

## Development

See [Development Guide](docs/development.md).

## License

MIT License

## Contributing

See [Contributing Guide](CONTRIBUTING.md).
```

#### Deployment Guide

```markdown
# Deployment Guide

## Option 1: Docker Compose (Recommended)

### Quick Deploy

```bash
docker-compose up -d
```

### Production Deploy

1. Use Nginx reverse proxy
2. Configure SSL certificates
3. Set up log rotation
4. Monitor service health

## Option 2: Manual Python Installation

### Steps

1. Create virtual environment
2. Install dependencies
3. Configure environment
4. Start service

## Option 3: Systemd Service

Create `/etc/systemd/system/audiobookshelf-bookwyrm-sync.service`:

```ini
[Unit]
Description=Audiobookshelf to BookWyrm Sync Service
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/project
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/uvicorn src.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

Start service:

```bash
sudo systemctl start audiobookshelf-bookwyrm-sync
sudo systemctl enable audiobookshelf-bookwyrm-sync
```
```

#### Troubleshooting Guide

```markdown
# Troubleshooting Guide

## Common Issues

### WebSocket Connection Fails

**Symptoms**: Logs show "WebSocket connection error"

**Solutions**:
1. Check ABS URL is correct
2. Verify ABS WebSocket port is accessible
3. Check firewall rules

### Book Not Found in BookWyrm

**Symptoms**: "Could not match book" warning in logs

**Solutions**:
1. Check ABS book metadata (ISBN, ASIN, title, author)
2. Verify BookWyrm has the book in its database
3. Try manually adding book to BookWyrm first

### HTTP Signature Authentication Failed

**Symptoms**: "401 Unauthorized" when calling BookWyrm

**Solutions**:
1. Verify BOOKWYRM_PRIVATE_KEY is correct
2. Check key_id in signature matches user's ActivityPub ID
3. Ensure BookWyrm domain uses HTTPS

### Progress Not Syncing

**Symptoms**: Progress updates in ABS not appearing in BookWyrm

**Solutions**:
1. Check pause detection threshold (PAUSE_DETECTION_MINUTES)
2. Verify auto-add is enabled (AUTO_ADD_BOOKS=true)
3. Check logs for errors

## Debug Mode

Enable debug logging:

```bash
LOG_LEVEL=DEBUG
```

Check logs:

```bash
docker-compose logs -f sync-service
```

## Getting Help

- GitHub Issues: [repo/issues]
- Discord: [server link]
- Documentation: [link]
```

#### Deliverables
- Complete README
- Installation guide
- Configuration guide
- Deployment guide
- Troubleshooting guide
- Developer guide
- API documentation
- Architecture diagrams

**Acceptance Criteria**:
- Documentation complete
- User can install from guide
- User can configure from guide
- Developer can contribute from guide

---

### Phase 11: Deployment (Week 8)

**Goal**: Deploy and test in production environment

#### Tasks
1. Deploy BookWyrm instance (if not done)
2. Deploy sync service
3. Configure reverse proxy
4. Setup SSL certificates
5. Test all features end-to-end
6. Monitor for errors
7. Performance tuning
8. Backup configuration
9. Document deployment specifics
10. Create runbooks for operations

#### Deployment Checklist

- [ ] BookWyrm instance deployed
- [ ] HTTPS configured with valid SSL
- [ ] Admin user created
- [ ] RSA key pair generated
- [ ] Audiobookshelf accessible
- [ ] ABS credentials obtained
- [ ] Sync service deployed
- [ ] Environment variables configured
- [ ] Database initialized
- [ ] Logging configured
- [ ] Health check passes
- [ ] First book synced successfully
- [ ] Progress updates working
- [ ] Auto-add working
- [ ] Errors monitored
- [ ] Backups configured
- [ ] Documentation updated

#### Monitoring

```bash
# Check service health
curl http://localhost:8000/health

# Check sync status
curl http://localhost:8000/status

# View logs
docker-compose logs -f sync-service

# Check database
docker exec -it sync-service sqlite3 /data/sync.db
```

#### Deliverables
- Production deployment
- Monitoring setup
- Backup procedures
- Operational runbooks
- Final documentation

**Acceptance Criteria**:
- Service running in production
- Books syncing automatically
- Progress updates working
- No critical errors
- Monitoring in place

---

## File Structure

```
audiobookshelf-bookwyrm-sync/
├── docker-compose.yml                   # Main docker-compose file
├── Dockerfile                           # Sync service container
├── .env.example                         # Environment template
├── .gitignore                           # Git ignore rules
├── README.md                            # Main documentation
├── pyproject.toml                       # Python dependencies
├── CLAUDE.md                            # AI instructions
├── RESEARCH.md                          # This file (research + plan)
├── TROUBLESHOOTING.md                   # Troubleshooting guide (created as issues found)
└── src/
    ├── main.py                          # FastAPI entry point
    ├── config.py                        # Pydantic settings
    ├── database/
    │   ├── __init__.py
    │   ├── models.py                    # SQLAlchemy models
    │   └── session.py                   # Database session manager
    ├── audiobookshelf/
    │   ├── __init__.py
    │   ├── client.py                    # ABS WebSocket client
    │   ├── models.py                    # ABS data models
    │   └── exceptions.py                # ABS-specific errors
    ├── bookwyrm/
    │   ├── __init__.py
    │   ├── client.py                    # ActivityPub client
    │   ├── signer.py                    # HTTP signature implementation
    │   ├── models.py                    # ActivityPub models
    │   └── exceptions.py                # BookWyrm-specific errors
    ├── book_matcher/
    │   ├── __init__.py
    │   ├── matcher.py                   # Book matching logic
    │   └── normalizer.py                # Title/author normalization
    ├── sync/
    │   ├── __init__.py
    │   ├── progress_syncer.py           # Progress sync logic
    │   ├── pause_detector.py            # Detect pause/stop events
    │   ├── completion_tracker.py       # Track completion
    │   └── auto_adder.py                # Auto-add books
    ├── utils/
    │   ├── __init__.py
    │   ├── logger.py                    # Logging setup
    │   ├── retry.py                     # Retry logic
    │   └── time.py                      # Time utilities
    └── schemas/
        ├── abs.py                       # ABS request/response schemas
        ├── bookwyrm.py                  # BookWyrm request/response schemas
        └── sync.py                      # Sync operation schemas

bookwyrm-instance/
├── docker-compose.yml                   # BookWyrm Docker setup
├── .env.example
├── README.md
├── nginx.conf.example                  # Nginx reverse proxy config
└── data/                               # BookWyrm data volume
    ├── images/
    ├── postgres/
    └── redis/

tests/
├── conftest.py                          # Pytest fixtures
├── unit/
│   ├── test_audiobookshelf_client.py
│   ├── test_bookwyrm_client.py
│   ├── test_book_matcher.py
│   ├── test_progress_syncer.py
│   ├── test_pause_detector.py
│   └── test_http_signer.py
├── integration/
│   ├── test_abs_integration.py
│   ├── test_bookwyrm_integration.py
│   └── test_full_sync_flow.py
└── e2e/
    └── test_end_to_end.py

docs/
├── installation.md
├── configuration.md
├── deployment.md
├── troubleshooting.md
├── api.md
├── development.md
├── architecture.md
└── contributing.md

examples/
├── docker-compose.example.yml
├── nginx.conf.example
└── .env.example
```

---

## Detailed Component Specifications

### AudiobookshelfClient

**Purpose**: Connect to Audiobookshelf via WebSocket and monitor progress updates

**Methods**:
```python
class AudiobookshelfClient:
    async def connect(self) -> None:
        """Connect to ABS WebSocket"""

    async def disconnect(self) -> None:
        """Disconnect from ABS WebSocket"""

    def on_progress_update(self, handler: Callable) -> None:
        """Set progress update handler"""

    async def get_current_progress(self, library_item_id: str) -> Dict:
        """Get current progress for a book"""

    async def get_library_metadata(self, library_item_id: str) -> Dict:
        """Get library item metadata"""

    def _login(self) -> str:
        """Login and return JWT token"""

    def _on_progress_event(self, data: Dict) -> None:
        """Handle WebSocket progress event"""
```

**Events**:
- `user_media_progress_updated` - Progress update received

**Data Structures**:
```python
@dataclass
class ProgressUpdate:
    library_item_id: str
    progress: float                 # 0.0-1.0
    current_time: float             # seconds
    duration: float                 # seconds
    is_finished: bool
    last_update: int                # timestamp
```

---

### BookWyrmClient

**Purpose**: Interact with BookWyrm via ActivityPub API

**Methods**:
```python
class BookWyrmClient:
    async def discover_user(self) -> str:
        """Discover user's ActivityPub ID via Webfinger"""

    async def search_book(self, title: str, author: str = None) -> List[Dict]:
        """Search for books"""

    async def get_book_by_isbn(self, isbn: str) -> Optional[Dict]:
        """Get book by ISBN"""

    async def add_book_to_shelf(self, book_id: str, shelf: str) -> bool:
        """Add book to shelf (to-read, reading, read, stopped-reading)"""

    async def update_reading_progress(self, book_id: str, progress_percent: int) -> None:
        """Update reading progress"""

    async def mark_as_finished(self, book_id: str) -> None:
        """Mark book as finished"""

    def _send_activity(self, url: str, activity: Dict) -> Dict:
        """Send ActivityPub activity (signs request)"""
```

---

### BookMatcher

**Purpose**: Match ABS books to BookWyrm books

**Methods**:
```python
class BookMatcher:
    async def match_book(self, abs_library_item_id: str) -> Optional[BookMapping]:
        """Match ABS book to BookWyrm book"""

    def _match_by_isbn(self, abs_metadata: Dict) -> Optional[Dict]:
        """Try to match by ISBN"""

    def _match_by_asin(self, abs_metadata: Dict) -> Optional[Dict]:
        """Try to match by ASIN"""

    def _match_by_title_author(self, abs_metadata: Dict) -> Optional[Dict]:
        """Try to match by title and author"""

    def _fuzzy_match(self, abs_metadata: Dict, search_results: List[Dict]) -> Optional[Dict]:
        """Fuzzy match search results"""

    def _normalize(self, text: str) -> str:
        """Normalize text for comparison"""
```

---

### ProgressSyncer

**Purpose**: Coordinate synchronization of progress updates

**Methods**:
```python
class ProgressSyncer:
    async def handle_progress_update(self, abs_library_item_id: str, progress_data: Dict) -> None:
        """Handle progress update from ABS"""

    async def _auto_add_book(self, abs_library_item_id: str) -> Optional[BookMapping]:
        """Automatically add book to BookWyrm"""

    async def _sync_to_bookwyrm(self, mapping: BookMapping, percentage: int, sync_type: str) -> None:
        """Sync progress to BookWyrm"""

    def _get_or_create_sync_state(self, abs_library_item_id: str) -> SyncState:
        """Get or create sync state"""
```

---

## Integration Flow

### Flow: New Book Detected

```
1. User starts listening to new audiobook
   ↓
2. ShelfPlayer sends progress to ABS
   ↓
3. ABS emits WebSocket event
   ↓
4. Sync Service receives event
   ↓
5. Check database: No mapping found
   ↓
6. Get ABS metadata (title, author, ISBN, ASIN)
   ↓
7. Book matcher searches BookWyrm
   ↓
8. Match found (e.g., by ISBN)
   ↓
9. Save mapping to database
   ↓
10. Add to BookWyrm "reading" shelf (method: POST /reading-status/start/{book_id})
   ↓
11. Sync initial progress (0%)
   ↓
12. Log success
```

### Flow: Progress Update (Paused)

```
1. User pauses listening (stop playback)
   ↓
2. No progress updates for PAUSE_DETECTION_MINUTES
   ↓
3. PauseDetector.is_paused() returns True
   ↓
4. ProgressSyncer handles update
   ↓
5. Load mapping from database
   ↓
6. Calculate percentage: current_time / duration * 100
   ↓
7. Create ActivityPub Comment activity
   ↓
8. Sign with HTTP signature
   ↓
9. POST to BookWyrm inbox
   ↓
10. BookWyrm updates progress
   ↓
11. Update database sync state
   ↓
12. Log success
```

### Flow: Book Completed

```
1. User finishes audiobook
   ↓
2. ABS emits event with isFinished=true or progress=1.0
   ↓
3. ProgressSyncer detects completion
   ↓
4. Calculate percentage: 100%
   ↓
5. Create ActivityPub Comment (progress=100)
   ↓
6. Sign and POST to BookWyrm
   ↓
7. Mark as finished (POST /reading-status/finish/{book_id})
   ↓
8. Update database (sync_state.bookwyrm_reading_status='read')
   ↓
9. Log completion
```

### Flow: No Match Found

```
1. New book detected
   ↓
2. Book matcher searches BookWyrm
   ↓
3. No match found (ISBN, ASIN, title+author all failed)
   ↓
4. Log warning: "Could not match book: [title] by [author]"
   ↓
5. Create database entry with NULL bookwyrm_book_id
   ↓
6. Continue monitoring progress (don't sync)
   ↓
7. User can manually add book to BookWyrm later
   ↓
8. Manual fix: Update database mapping
   ↓
9. Future progress syncs will work
```

---

## Testing Strategy

### Unit Tests

**Coverage Goal**: >80% of code

**Components to Test**:
- AudiobookshelfClient: WebSocket connection, event handling
- BookWyrmClient: API calls, HTTP signatures
- BookMatcher: All matching strategies
- ProgressSyncer: Sync logic, auto-add
- PauseDetector: Pause detection logic
- HTTPSignatureSigner: Signing logic
- Database models: CRUD operations

**Testing Tools**:
- pytest (test runner)
- pytest-asyncio (async tests)
- pytest-mock (mocking)
- pytest-cov (coverage)
-faker (test data)

### Integration Tests

**Scenarios**:
1. ABS WebSocket → Progress Syncer
2. Book Matcher → BookWyrm Client
3. Full sync flow with mocked servers
4. Error handling and retry logic
5. Database operations

**Mock Servers**:
- Mock ABS WebSocket server
- Mock BookWyrm HTTP server
- Mock in-memory database

### End-to-End Tests

**Prerequisites**:
- Real ABS server running
- Real BookWyrm instance running
- Test data prepared

**Scenarios**:
1. Add new book and sync initial progress
2. Update progress on pause
3. Complete book and mark as finished
4. Handle book not found
5. Handle connection failures

**Test Data**:
- 5-10 audiobooks in ABS
- Corresponding books in BookWyrm
- Mix of ISBN, ASIN, and title+author matches

### Performance Tests

**Metrics**:
- WebSocket connection time
- Book match latency
- Progress sync latency
- Database query performance
- Memory usage
- CPU usage

**Tools**:
- pytest-benchmark
- locust (load testing)
- memory_profiler

---

## Deployment Guide

### Option 1: Docker Compose (Recommended)

**Prerequisites**:
- Docker 20.10+
- Docker Compose 2.20+

**Steps**:

1. Clone repository:
```bash
git clone https://github.com/your-username/audiobookshelf-bookwyrm-sync.git
cd audiobookshelf-bookwyrm-sync
```

2. Configure environment:
```bash
cp .env.example .env
nano .env  # Edit with your settings
```

3. Start services:
```bash
docker-compose up -d
```

4. Check status:
```bash
docker-compose ps
curl http://localhost:8000/health
```

5. View logs:
```bash
docker-compose logs -f sync-service
```

### Option 2: Manual Python Installation

**Prerequisites**:
- Python 3.11+
- pip
- SQLite3

**Steps**:

1. Create virtual environment:
```bash
python3.11 -m venv venv
source venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment:
```bash
cp .env.example .env
nano .env  # Edit with your settings
```

4. Initialize database:
```bash
python -m src.database.init_db
```

5. Start service:
```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

### Option 3: Systemd Service (Production)

**Prerequisites**:
- Python 3.11+
- Systemd

**Steps**:

1. Install system-wide:
```bash
sudo apt install python3.11 python3-pip
sudo pip3 install -r requirements.txt
```

2. Create environment file:
```bash
sudo nano /etc/audiobookshelf-bookwyrm-sync/.env
```

3. Create systemd service:
```bash
sudo nano /etc/systemd/system/audiobookshelf-bookwyrm-sync.service
```

```ini
[Unit]
Description=Audiobookshelf to BookWyrm Sync Service
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/opt/audiobookshelf-bookwyrm-sync
Environment="PATH=/opt/audiobookshelf-bookwyrm-sync/venv/bin"
EnvironmentFile=/etc/audiobookshelf-bookwyrm-sync/.env
ExecStart=/opt/audiobookshelf-bookwyrm-sync/venv/bin/uvicorn src.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

4. Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable audiobookshelf-bookwyrm-sync
sudo systemctl start audiobookshelf-bookwyrm-sync
sudo systemctl status audiobookshelf-bookwyrm-sync
```

### SSL Configuration

**Required for BookWyrm ActivityPub federation**

Using Let's Encrypt:

```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate (if using Nginx)
sudo certbot --nginx -d bookwyrm.your-domain.com

# Auto-renewal is configured automatically
sudo certbot renew --dry-run
```

Add to Nginx config:

```nginx
server {
    listen 443 ssl http2;
    server_name bookwyrm.your-domain.com;

    ssl_certificate /etc/letsencrypt/live/bookwyrm.your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/bookwyrm.your-domain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;

    # ... rest of config
}
```

---

## Challenges & Solutions

### Challenge 1: No Traditional REST API for BookWyrm

**Problem**: BookWyrm doesn't have REST API with simple authentication tokens. Uses ActivityPub federation with HTTP signatures.

**Solution**:
- Implement HTTP Signature Authentication (RSA-SHA256)
- Create ActivityPub message objects
- Sign all POST requests with HTTP signature
- Use Webfinger for user discovery

**Code Reference**: `src/bookwyrm/signer.py`

---

### Challenge 2: Time vs Page Progress

**Problem**: Audiobooks track progress by time, BookWyrm by pages or percentages.

**Solution**:
- Convert time to percentage: `percentage = (current_time / total_duration) * 100`
- Use `progressMode: "PGP"` (percentage mode) in ActivityPub Comment
- Store total duration in database for future reference

**Code Reference**: `src/utils/time.py`

---

### Challenge 3: Book Matching Accuracy

**Problem**: Matching audiobooks to BookWyrm books can be inaccurate with just title/author.

**Solution**:
- Multi-strategy matching with priority: ISBN → ASIN → Title+Author
- Fuzzy matching with confidence scoring
- Database of mapping for future reference
- Manual fallback when no match found

**Code Reference**: `src/book_matcher/matcher.py`

---

### Challenge 4: WebSocket Reconnection

**Problem**: ABS WebSocket may disconnect unexpectedly.

**Solution**:
- Implement exponential backoff reconnection
- Track reconnection attempts
- Limit max retries with cooldown period
- Log all reconnection events

**Code Reference**: `src/audiobookshelf/client.py`

---

### Challenge 5: Idempotency

**Problem**: Duplicate progress updates could cause issues.

**Solution**:
- Track last synced progress in database
- Compare current progress with last synced before updating
- Only sync if progress changed significantly (>1%)
- Use database unique constraints

**Code Reference**: `src/sync/progress_syncer.py`

---

### Challenge 6: HTTPS Requirement

**Problem**: ActivityPub federation requires HTTPS for BookWyrm domain.

**Solution**:
- Use reverse proxy (Nginx)
- Obtain SSL certificate (Let's Encrypt)
- Configure automatic renewal
- Redirect HTTP to HTTPS

**Code Reference**: `nginx.conf.example`

---

### Challenge 7: Error Handling

**Problem**: Network failures, API errors, and authentication issues can occur.

**Solution**:
- Custom exception classes for each component
- Retry logic with exponential backoff
- Comprehensive error logging
- Graceful degradation (continue with other operations)

**Code Reference**: All `exceptions.py` files

---

### Challenge 8: Pause Detection

**Problem**: Need to detect when user stops listening to sync progress.

**Solution**:
- Track last activity timestamp per book
- Define pause threshold (configurable, default 5 minutes)
- Consider paused if no updates for threshold time
- Sync immediately on completion (`isFinished=true`)

**Code Reference**: `src/sync/pause_detector.py`

---

## Future Enhancements

### Short-term (Next 3 months)

1. **Mobile Notifications**
   - Notify user when books are added
   - Notify when books are completed
   - Implement via push notifications or email

2. **Web Dashboard**
   - Vue.js dashboard for monitoring sync status
   - View book mappings
   - Manual triggers for sync
   - Error log viewer

3. **Two-way Sync**
   - Read progress from BookWyrm
   - Sync back to Audiobookshelf
   - Handle conflicts (last write wins)

4. **Review Syncing**
   - Sync reviews/ratings from BookWyrm
   - Add to Audiobookshelf as notes
   - Or sync from ABS to BookWyrm

### Medium-term (3-6 months)

5. **Multi-user Support**
   - Support multiple ABS users
   - Each user maps to different BookWyrm account
   - Permission-based access

6. **Custom Shelves**
   - Support custom BookWyrm shelves
   - Map ABS tags/categories to shelves
   - Auto-categorize books

7. **Batch Operations**
   - Batch sync all books
   - Backfill historical progress
   - Export/import book mappings

8. **Metrics & Analytics**
   - Sync statistics dashboard
   - Success rate tracking
   - Performance metrics (latency, throughput)

### Long-term (6-12 months)

9. **Multiple BookWyrm Instances**
   - Support syncing to multiple instances
   - Create redundant backups
   - Federation with different communities

10. **Machine Learning Matching**
    - Improve book matching accuracy
    - Learn from manual corrections
    - Suggest matches with confidence scores

11. **Progress Visualization**
    - Generate progress charts
    - Track listening habits over time
    - Export reports

12. **Plugin System**
    - Allow custom sync rules
    - Plugin API for extensions
    - Community plugins

13. **Official BookWyrm REST API**
    - Work with BookWyrm maintainers
    - Contribute to REST API development
    - Simplify integration when available

---

## References

### Audiobookshelf

- **API Documentation**: https://api.audiobookshelf.org/
- **GitHub Repository**: https://github.com/advplyr/audiobookshelf
- **Discussion Board**: https://github.com/advplyr/audiobookshelf/discussions
- **WebSocket Protocol**: Socket.IO
- **License**: GPL-3.0

### BookWyrm

- **Documentation**: https://docs.joinbookwyrm.com/
- **GitHub Repository**: https://github.com/bookwyrm-social/bookwyrm
- **ActivityPub Spec**: https://www.w3.org/TR/activitypub/
- **HTTP Signature Auth**: https://datatracker.ietf.org/doc/html/draft-cavage-http-signatures
- **License**: AGPL-3.0

### Third-Party Clients

- **Plappa**: https://github.com/LeoKlaus/plappa
- **ShelfPlayer**: https://github.com/rasmuslos/ShelfPlayer
- **Official App**: https://github.com/advplyr/audiobookshelf-app

### Python Libraries

- **FastAPI**: https://fastapi.tiangolo.com/
- **Python-SocketIO**: https://python-socketio.readthedocs.io/
- **SQLAlchemy**: https://www.sqlalchemy.org/
- **Pydantic**: https://docs.pydantic.dev/
- **aiohttp**: https://docs.aiohttp.org/
- **cryptography**: https://cryptography.io/

### ActivityPub

- **W3C Specification**: https://www.w3.org/TR/activitypub/
- **WebFinger**: https://datatracker.ietf.org/doc/html/rfc7033
- **HTTP Signatures**: https://datatracker.ietf.org/doc/html/draft-cavage-http-signatures
- **BookWyrm ActivityPub Docs**: https://docs.joinbookwyrm.com/activitypub.html

### Alternatives Research

- **StoryGraph API Research**: https://github.com/ym496/storygraph-api
- **good-audible-story-sync**: https://github.com/cheshire137/good-audible-story-sync
- **Open Library API**: https://openlibrary.org/developers/api
- **Calibre**: https://manual.calibre-ebook.com/server.html

---

## Appendix A: Environment Variables

### Audiobookshelf Configuration

```bash
# ABS Server URL (http:// or https://)
ABS_URL=http://audiobookshelf.your-domain.com:8080

# ABS User Credentials
ABS_USERNAME=your_username
ABS_PASSWORD=your_password

# Optional: ABS API Token (if obtained via Config > Users)
# ABS_API_TOKEN=your_api_token
```

### BookWyrm Configuration

```bash
# BookWyrm Domain (must be HTTPS for ActivityPub)
BOOKWYRM_DOMAIN=bookwyrm.your-domain.com

# BookWyrm Username
BOOKWYRM_USERNAME=your_username

# RSA Private Key for HTTP Signatures (PEM format)
BOOKWYRM_PRIVATE_KEY="-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC...
-----END PRIVATE KEY-----"

# BookWyrm User ID (discovered automatically, optional to set)
# BOOKWYRM_USER_ID=https://bookwyrm.your-domain.com/user/username/
```

### Sync Configuration

```bash
# Auto-add books to BookWyrm when first detected
AUTO_ADD_BOOKS=true

# Sync progress on pause detection
SYNC_ON_PAUSE=true

# Sync progress on book completion
SYNC_ON_COMPLETION=true

# Pause detection threshold (minutes of inactivity)
PAUSE_DETECTION_MINUTES=5

# Minimum progress change to trigger sync (percentage)
MIN_PROGRESS_CHANGE=1
```

### Database Configuration

```bash
# SQLite database path
DATABASE_PATH=/data/sync.db

# Database backup schedule (cron format)
DB_BACKUP_SCHEDULE="0 2 * * *"  # Daily at 2 AM
```

### Logging Configuration

```bash
# Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_LEVEL=INFO

# Log file path
LOG_PATH=/data/logs/sync.log

# Log format: text, json
LOG_FORMAT=text

# Log rotation: max file size in MB
LOG_MAX_SIZE=10

# Number of log files to keep
LOG_BACKUP_COUNT=5
```

### Advanced Configuration

```bash
# WebSocket reconnection attempts
WS_MAX_RETRIES=10

# WebSocket reconnection base delay (seconds)
WS_RETRY_BASE_DELAY=1

# WebSocket reconnection max delay (seconds)
WS_RETRY_MAX_DELAY=60

# HTTP request timeout (seconds)
HTTP_TIMEOUT=30

# Retry max attempts
RETRY_MAX_ATTEMPTS=3

# Retry base delay (seconds)
RETRY_BASE_DELAY=1

# Retry max delay (seconds)
RETRY_MAX_DELAY=60
```

---

## Appendix B: Database Schema

### BookMapping Table

```sql
CREATE TABLE book_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abs_library_item_id TEXT UNIQUE NOT NULL,
    bookwyrm_book_id TEXT NOT NULL,
    bookwyrm_edition_id TEXT,
    matched_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    abs_title TEXT,
    abs_author TEXT,
    abs_isbn TEXT,
    abs_asin TEXT,
    bookwyrm_title TEXT,
    confidence REAL DEFAULT 0.0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### SyncState Table

```sql
CREATE TABLE sync_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abs_library_item_id TEXT UNIQUE NOT NULL,
    last_synced_progress REAL DEFAULT 0.0,
    last_synced_at DATETIME,
    bookwyrm_reading_status TEXT,  -- to-read, reading, read, stopped-reading
    last_activity_at DATETIME,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (abs_library_item_id) REFERENCES book_mappings(abs_library_item_id)
);
```

### SyncLog Table

```sql
CREATE TABLE sync_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    abs_library_item_id TEXT,
    bookwyrm_book_id TEXT,
    operation TEXT,  -- add_book, update_progress, finish_book, error
    status TEXT,  -- success, failed
    message TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

### Indexes

```sql
CREATE INDEX idx_book_mappings_abs_id ON book_mappings(abs_library_item_id);
CREATE INDEX idx_book_mappings_bw_id ON book_mappings(bookwyrm_book_id);
CREATE INDEX idx_sync_state_abs_id ON sync_state(abs_library_item_id);
CREATE INDEX idx_sync_logs_abs_id ON sync_logs(abs_library_item_id);
CREATE INDEX idx_sync_logs_created ON sync_logs(created_at);
```

---

## Appendix C: ActivityPub Message Examples

### Add to Shelf (Start Reading)

```json
{
  "@context": "https://www.w3.org/ns/activitystreams",
  "type": "Create",
  "actor": "https://bookwyrm.social/user/your-username/",
  "id": "https://bookwyrm.social/user/your-username/activity/12345",
  "published": "2025-02-08T12:00:00Z",
  "to": ["https://www.w3.org/ns/activitystreams#Public"],
  "cc": ["https://bookwyrm.social/user/your-username/followers"],
  "object": {
    "type": "Shelf",
    "id": "https://bookwyrm.social/user/your-username/shelf/reading",
    "name": "reading",
    "totalItems": 1,
    "items": [
      {
        "type": "Edition",
        "id": "https://bookwyrm.social/book/12345"
      }
    ]
  }
}
```

### Update Reading Progress

```json
{
  "@context": "https://www.w3.org/ns/activitystreams",
  "type": "Create",
  "actor": "https://bookwyrm.social/user/your-username/",
  "id": "https://bookwyrm.social/user/your-username/activity/12346",
  "published": "2025-02-08T12:30:00Z",
  "to": ["https://www.w3.org/ns/activitystreams#Public"],
  "cc": ["https://bookwyrm.social/user/your-username/followers"],
  "object": {
    "type": "Comment",
    "id": "https://bookwyrm.social/user/your-username/comment/789",
    "attributedTo": "https://bookwyrm.social/user/your-username/",
    "inReplyTo": "https://bookwyrm.social/book/12345",
    "readingStatus": "reading",
    "progress": 50,
    "progressMode": "PGP",
    "content": "<p>Progress: 50%</p>",
    "published": "2025-02-08T12:30:00Z",
    "to": ["https://www.w3.org/ns/activitystreams#Public"],
    "cc": ["https://bookwyrm.social/user/your-username/followers"]
  }
}
```

### Mark as Finished

```json
{
  "@context": "https://www.w3.org/ns/activitystreams",
  "type": "Create",
  "actor": "https://bookwyrm.social/user/your-username/",
  "id": "https://bookwyrm.social/user/your-username/activity/12347",
  "published": "2025-02-08T12:45:00Z",
  "to": ["https://www.w3.org/ns/activitystreams#Public"],
  "cc": ["https://bookwyrm.social/user/your-username/followers"],
  "object": {
    "type": "Shelf",
    "id": "https://bookwyrm.social/user/your-username/shelf/read",
    "name": "read",
    "totalItems": 1,
    "items": [
      {
        "type": "Edition",
        "id": "https://bookwyrm.social/book/12345"
      }
    ]
  }
}
```

---

## Appendix D: Troubleshooting Checklist

### WebSocket Issues

- [ ] ABS URL is correct (http:// or https://)
- [ ] ABS WebSocket port is accessible (check firewall)
- [ ] ABS credentials are correct
- [ ] ABS is running and accessible
- [ ] WebSocket upgrade headers allowed in reverse proxy

### Book Matching Issues

- [ ] ABS book metadata includes ISBN or ASIN
- [ ] Book has corresponding entry in BookWyrm
- [ ] Title and author are accurate in ABS
- [ ] BookWyrm search working manually
- [ ] Login to BookWyrm and check book exists

### HTTP Signature Issues

- [ ] BOOKWYRM_PRIVATE_KEY is correct (PEM format)
- [ ] Private key matches BookWyrm user account
- [ ] BookWyrm domain uses HTTPS
- [ ] SSL certificate is valid
- [ ] Headers formatted correctly (Date, Digest, Signature)

### Progress Sync Issues

- [ ] PAUSE_DETECTION_MINUTES is appropriate
- [ ] AUTO_ADD_BOOKS is enabled
- [ ] Database has book mapping
- [ ] Progress converting correctly
- [ ] BookWyrm API accessible

### Database Issues

- [ ] DATABASE_PATH is writable
- [ ] SQLite file exists
- [ ] Database permissions correct
- [ ] Tables created successfully
- [ ] No corruption (run `PRAGMA integrity_check`)

### General Issues

- [ ] All environment variables set
- [ ] Docker container running
- [ ] Logs show no errors
- [ ] Check logs: `docker-compose logs -f sync-service`
- [ ] Check health: `curl http://localhost:8000/health`

---

## Appendix E: Security Considerations

### Secrets Management

- **Never commit secrets to git**
- Use `.env` file (ignored by `.gitignore`)
- Use Docker secrets or environment variables in production
- Consider using secret management service (HashiCorp Vault, AWS Secrets Manager)

### HTTPS Required

- BookWyrm MUST use HTTPS for ActivityPub federation
- Use valid SSL certificates (Let's Encrypt)
- Configure automatic renewal
- Disable weak SSL protocols and ciphers

### Access Control

- Use strong passwords for ABS and BookWyrm
- Restrict access to sync service (internal network only)
- Use API tokens instead of passwords where possible
- Implement rate limiting on sync endpoints

### Authentication

- ABS: Use JWT tokens (short expiration)
- BookWyrm: Use RSA keys (key rotation recommended)
- Implement session timeouts
- Monitor for authentication failures

### Data Privacy

- All data stays on your servers (self-hosted)
- No data sent to third-party services
- BookWyrm is federated (data on your instance only)
- Configure BookWyrm privacy settings appropriately

### Network Security

- Use firewall rules to restrict access
- Enable TLS 1.2+ only
- Use reverse proxy (Nginx) for SSL termination
- Monitor for suspicious activity

### Auditing

- Enable detailed logging
- Log all sync operations
- Monitor for errors and failures
- Regular security audits

### Updates

- Keep all dependencies updated
- Monitor for security vulnerabilities
- Subscribe to security advisories
- Test updates before deploying

---

## Conclusion

This implementation plan provides a comprehensive approach to building an automated synchronization service between Audiobookshelf and BookWyrm. The plan includes:

- **Complete research findings** from all platforms
- **Detailed system architecture** with component specifications
- **Step-by-step implementation plan** across 11 phases
- **Testing strategy** for quality assurance
- **Deployment guide** for production use
- **Solutions to key challenges** with code references
- **Future enhancement roadmap**

The implementation respects your privacy requirements by:
- Self-hosting all components (except optional public BookWyrm federation)
- Using open-source software with permissive licenses
- Keeping data on your infrastructure (autonomy)
- Avoiding third-party data collection

Estimated **development timeline**: 8 weeks for full implementation

The project is ready to begin with Phase 1: Core Infrastructure.

---

**Document Version**: 1.0
**Last Updated**: February 8, 2026
**Maintained By**: [Your Name]

**For AI Validation**: This document contains all research findings, architecture details, and implementation plans needed for another AI agent to understand, validate, and continue development of this project.

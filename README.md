# Abs2Wyrm

Automatically synchronize audiobook reading progress from Audiobookshelf to BookWyrm in real-time.

---

## 🎯 Project Status

**Phase**: Planning Complete - Ready for Implementation
**Last Updated**: February 8, 2026

---

## 📚 Documentation

| Document | Description |
|----------|-------------|
| **[MASTER_TODO.md](MASTER_TODO.md)** | Complete task list for all implementation phases |
| **[RESEARCH.md](RESEARCH.md)** | Research findings on Audiobookshelf, BookWyrm, and alternatives |
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | System architecture, data flow, and component design |
| **[IMPLEMENTATION.md](IMPLEMENTATION.md)** | Step-by-step implementation guide for AI agents |
| **[AGENTS.md](AGENTS.md)** | Coding guidelines and project-specific requirements |

---

## ✨ Features

- 🎧 **Real-time sync** via WebSocket connection to Audiobookshelf
- 📚 **Automatic book matching** using ISBN, ASIN, or fuzzy title+author matching
- 🔄 **Smart progress detection** with configurable pause detection and progress deltas
- 👥 **Multi-user support** - multiple users can sync independently
- 🔒 **Privacy-focused** - self-hosted, encrypted credentials, no third-party data sharing
- 🔔 **Notifications** via ntfy for book additions, completions, and errors
- 🕸️ **Webhook support** for custom integrations
- 📊 **Prometheus metrics** for monitoring sync operations
- 🛠️ **Manual mapping** interface for books that don't auto-match
- 📥 **Import utility** to backfill existing audiobook progress

---

## 🏗️ Architecture Highlights

### Components

```
Audiobookshelf (WebSocket) → Sync Service → BookWyrm (Session Auth)
                                    ↓
                            SQLite Database
                                    ↓
                          Monitoring & Alerts
```

### Key Design Decisions

1. **BookWyrm Authentication**: Uses session-based authentication (cookies + CSRF tokens), NOT ActivityPub HTTP signatures
2. **Multi-User from Day One**: Database schema supports multiple users to avoid future migration
3. **Smart Pause Detection**: Multiple triggers (inactivity, progress delta, explicit pause, completion)
4. **High Confidence Matching**: 90%+ confidence required for auto-add to prevent false positives
5. **Rate Limiting**: Built-in request throttling to respect BookWyrm API limits

---

## 🚀 Quick Start (Post-Implementation)

### Prerequisites

- Docker & Docker Compose 20.10+
- Audiobookshelf server running
- BookWyrm instance (self-hosted or public)
- Python 3.11+ (for development)

### Installation

```bash
# Clone repository
git clone <repository-url>
cd audiobook-storygraph

# Configure environment
cp .env.example .env
nano .env  # Edit configuration

# Start service
docker-compose up -d

# Check health
curl http://localhost:8000/health

# View logs
docker-compose logs -f
```

### Configuration

Edit `.env` with your settings:

```bash
# Audiobookshelf
ABS_URL=http://audiobookshelf:8080

# BookWyrm
BOOKWYRM_DOMAIN=bookwyrm.social  # or your self-hosted instance

# Security - Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
ENCRYPTION_KEY=<generate-with-cryptography>

# Database (use 4 slashes for absolute paths in Docker)
DATABASE_URL=sqlite+aiosqlite:////data/sync.db

# Default User (Optional - creates user automatically on startup)
# Use either abs_api_key (recommended) OR abs_password
DEFAULT_USER_USERNAME=your_audiobookshelf_username
DEFAULT_USER_ABS_API_KEY=your_abs_api_token  # Generate in ABS Settings > Account
# DEFAULT_USER_ABS_PASSWORD=your_abs_password  # Alternative to API key
DEFAULT_USER_BOOKWYRM_USERNAME=your_bookwyrm_username
DEFAULT_USER_BOOKWYRM_PASSWORD=your_bookwyrm_password

# Sync Settings
AUTO_ADD_BOOKS=true
PAUSE_DETECTION_MINUTES=2
MIN_PROGRESS_CHANGE=5

# Timezone used when converting ABS startedAt/finishedAt to BookWyrm dates
# Use an IANA timezone name (example: America/New_York)
SYNC_TIMEZONE=America/New_York

# Monitoring
ENABLE_NTFY=false
NTFY_URL=https://ntfy.sh/your-topic
ENABLE_WEBHOOKS=false
WEBHOOK_URL=https://your-webhook.com/endpoint
```

#### User Management

**Option 1: Default User (Recommended for single-user setup)**

Add credentials to `.env` file and the user will be created automatically on startup:

```bash
DEFAULT_USER_USERNAME=myusername
DEFAULT_USER_ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
DEFAULT_USER_BOOKWYRM_USERNAME=mybookwyrmuser
DEFAULT_USER_BOOKWYRM_PASSWORD=MySecurePass123!
```

**Option 2: API Registration (Multi-user setup)**

Use the API to register users manually:

```bash
curl -X POST http://localhost:8000/api/users \
  -H "Content-Type: application/json" \
  -d '{
    "username": "myusername",
    "abs_api_key": "your_audiobookshelf_api_token",
    "bookwyrm_username": "mybookwyrmuser",
    "bookwyrm_password": "MySecurePass123!"
  }'
```

**Getting your Audiobookshelf API Key:**
1. Open Audiobookshelf web interface
2. Go to Settings > Account
3. Click "Generate API Token"
4. Copy the token (starts with `eyJhbGciO...`)

**Password Requirements:**
- Minimum 12 characters
- At least 1 uppercase letter
- At least 1 lowercase letter
- At least 1 number
- At least 1 special character

---

## 📚 Manual Book Mapping

When automatic book matching fails (no ISBN/ASIN match, poor title/author match), you can manually create a mapping between an Audiobookshelf book and a BookWyrm book.

### When Do You Need Manual Mapping?

- Book exists in both systems but has different metadata (different ISBN, missing ASIN, etc.)
- Fuzzy matching confidence is too low (<80%)
- You want to force a specific mapping

### How to Create a Manual Mapping

**Step 1: Get the Audiobookshelf Library Item ID**

```bash
# Check logs for unmatched books
docker logs audiobook-sync | grep "No mapping found"

# Example output:
# No mapping found for book: Task Force Hammer (ID: dae3ab63-69e1-4634-84ce-64555c7129fe)
```

The ID is the UUID in parentheses: `dae3ab63-69e1-4634-84ce-64555c7129fe`

**Step 2: Find the BookWyrm Book ID**

1. Search for the book on your BookWyrm instance (e.g., bookwyrm.social)
2. Open the book's page
3. Look at the URL: `https://bookwyrm.social/book/1894739`
4. The book ID is the number at the end: `1894739`

**Step 3: Create the Mapping**

Use the `manual_map_book.py` utility script:

```bash
# Syntax: python3 manual_map_book.py <abs_library_item_id> <bookwyrm_book_id>
python3 manual_map_book.py dae3ab63-69e1-4634-84ce-64555c7129fe 1894739
```

**Output:**
```
✓ Successfully created manual mapping:
  Audiobookshelf: Task Force Hammer (dae3ab63-69e1-4634-84ce-64555c7129fe)
  BookWyrm: Task Force Hammer (Book ID: 1894739)
```

**Step 4: Verify the Mapping**

The next time progress updates for that book, it will sync to BookWyrm automatically:

```bash
# Watch logs for sync activity
docker logs audiobook-sync -f | grep "Task Force Hammer"
```

### Future Improvement: API Endpoint

Manual mapping via API endpoint is planned for Phase 6.5:

```bash
# Coming soon:
curl -X POST http://localhost:8000/api/mappings \
  -H "Content-Type: application/json" \
  -d '{
    "abs_library_item_id": "dae3ab63-69e1-4634-84ce-64555c7129fe",
    "bookwyrm_book_id": 1894739
  }'
```

---

## 🔧 Development

### Setup Development Environment

```bash
# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Run tests
pytest tests/ -v --cov=src

# Run linting
black src/ tests/
mypy src/
flake8 src/ tests/

# Start development server
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### Running Tests

```bash
# All tests
pytest

# Specific test file
pytest tests/unit/test_bookwyrm_client.py

# With coverage
pytest --cov=src --cov-report=html

# Integration tests
pytest tests/integration/ -v

# E2E tests (requires running services)
pytest tests/e2e/ -v
```

---

## 📖 Implementation Guide

This project is designed to be implemented by AI agents working in parallel. See **[IMPLEMENTATION.md](IMPLEMENTATION.md)** for detailed phase-by-phase instructions.

### Implementation Phases

1. **Phase 1**: Core Infrastructure (Week 1)
2. **Phase 2**: ABS WebSocket Client (Week 2)
3. **Phase 3**: BookWyrm Session Auth (Week 2-3)
4. **Phase 4**: BookWyrm Client (Week 3)
5. **Phase 4.5**: Multi-User Support (Week 3-4)
6. **Phase 5**: Book Matching (Week 4)
7. **Phase 6**: Progress Sync Logic (Week 4-5)
8. **Phase 6.5**: Manual Mapping API (Week 5)
9. **Phase 7**: BookWyrm Instance Setup (Week 5-6)
10. **Phase 7.5**: Monitoring & Alerts (Week 6)
11. **Phase 8**: Error Handling (Week 6-7)
12. **Phase 8.5**: Import/Export Utilities (Week 7)
13. **Phase 9**: Testing (Week 7-8)
14. **Phase 10**: Documentation (Week 8)
15. **Phase 11**: Deployment (Week 8)

**Total Timeline**: 8 weeks

---

## 🔐 Security

- ✅ All passwords encrypted with Fernet (cryptography library)
- ✅ Session cookies encrypted before database storage
- ✅ No secrets in git (`.env` excluded)
- ✅ CSRF token validation for all BookWyrm POST requests
- ✅ Rate limiting to prevent abuse
- ✅ Input validation with Pydantic schemas

---

## 📊 Monitoring

### Health Endpoints

```bash
# Health check
GET /health

# Detailed status
GET /status

# Prometheus metrics
GET /metrics
```

### ntfy Notifications

Receive notifications for:
- 📗 Book added to BookWyrm
- ✅ Book completed
- ⚠️ Sync failures
- 🔐 Authentication errors
- 📊 Daily summary

### Webhooks

Send events to custom endpoints:
- `book.added` - New book matched and added
- `book.completed` - Book finished
- `sync.failed` - Sync operation failed
- `user.added` - New user created

---

## 🤝 Contributing

See **[AGENTS.md](AGENTS.md)** for coding guidelines and standards.

### Code Quality

- **Formatting**: Black (line length 88)
- **Type Checking**: mypy with strict mode
- **Linting**: flake8
- **Testing**: pytest with >80% coverage requirement
- **Documentation**: Google-style docstrings

---

## 📜 License

MIT License - See LICENSE file for details

---

## 🙏 Acknowledgments

- **Audiobookshelf** - Self-hosted audiobook server (GPL-3.0)
- **BookWyrm** - Federated social reading platform (AGPL-3.0)
- **FastAPI** - Modern Python web framework
- **SQLAlchemy** - Python ORM

---

## 📞 Support

- **Issues**: Create an issue on GitHub
- **Documentation**: See docs/ folder (post-implementation)
- **Discussions**: GitHub Discussions

---

## 🗺️ Roadmap

### Current Release (v1.0)
- ✅ Real-time progress sync
- ✅ Multi-user support
- ✅ Manual mapping interface
- ✅ ntfy notifications
- ✅ Prometheus metrics

### Future Enhancements
- [ ] Two-way sync (BookWyrm → ABS)
- [ ] Review/rating synchronization
- [ ] Custom shelf mapping
- [ ] Web dashboard UI
- [ ] Machine learning for book matching
- [ ] Support for additional platforms

---

**Ready to implement?** Start with **[IMPLEMENTATION.md](IMPLEMENTATION.md)** Phase 1!

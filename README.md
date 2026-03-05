# Abs2Wyrm

Automatically synchronize audiobook reading progress from Audiobookshelf to BookWyrm in real-time.

---

## 🎯 Project Status

**Phase**: ✅ Production Ready - Fully Implemented & Tested
**Last Updated**: February 19, 2026

The service has been fully implemented, tested with a local BookWyrm instance, and is ready for production deployment.

---

## 📚 Documentation

| Document | Description |
|----------|-------------|
| **[DEPLOYMENT.md](DEPLOYMENT.md)** | Production deployment guide with step-by-step instructions |
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | System architecture, data flow, and component design |
| **[AGENTS.md](AGENTS.md)** | Coding guidelines and development requirements |
| **[TROUBLESHOOT.md](TROUBLESHOOT.md)** | Known issues, fixes, and debugging tips |
| **[RESEARCH.md](RESEARCH.md)** | Research findings on Audiobookshelf and BookWyrm APIs |

---

## ✨ Features

- 🎧 **Real-time sync** via WebSocket connection to Audiobookshelf
- 📚 **Automatic book matching** using ISBN, ASIN, or fuzzy title+author matching
- 🆕 **Automatic book creation** in BookWyrm for niche/self-published audiobooks
- 🔍 **Metadata validation** with auto-fix workflow (ABS Quick Match, rescan, external ISBN lookup)
- 📦 **Bulk sync utility** to backfill finished books from Audiobookshelf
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

## 🚀 Quick Start

### Prerequisites

- Docker & Docker Compose 20.10+
- **Audiobookshelf server** running (accessible via HTTP/HTTPS)
- **BookWyrm instance** (self-hosted or public like bookwyrm.social)
- Python 3.11+ (for development only)

### Installation

```bash
# Clone repository
git clone ssh://git@192.168.0.163:555/twebb/Abs2Wyrm.git
cd Abs2Wyrm

# Configure environment
cp .env.example .env
nano .env  # Edit with your credentials (see Configuration section below)

# Start service
docker-compose up -d --build

# Check health
curl http://localhost:8000/health

# View logs
docker-compose logs -f audiobook-sync

# (Optional) Validate your Audiobookshelf metadata before first sync
./scripts/validate_abs_metadata.sh

# (Optional) Backfill finished books from Audiobookshelf
./scripts/sync_finished_books.sh --period=year
```

For detailed production deployment instructions, see **[DEPLOYMENT.md](DEPLOYMENT.md)**.

### Configuration

Create a `.env` file with your settings. See `.env.example` or `.env.production.example` for templates.

#### Required Variables

```bash
# === Audiobookshelf Configuration ===
ABS_URL=http://192.168.0.163:13378
# The base URL of your Audiobookshelf server
# Examples:
#   - http://localhost:13378 (local)
#   - http://192.168.0.163:13378 (LAN)
#   - https://audiobooks.example.com (HTTPS)

# === BookWyrm Configuration ===
BOOKWYRM_DOMAIN=bookwyrm.webbs.page
# Your BookWyrm instance domain (without https://)
# Examples:
#   - bookwyrm.social (public instance)
#   - bookwyrm.webbs.page (self-hosted)
#   - localhost:8000 (local testing)

BOOKWYRM_USE_HTTP=false
# Set to 'true' for local HTTP testing (default: false for production HTTPS)
# Production deployments should use HTTPS (false)

# === Security ===
ENCRYPTION_KEY=your_fernet_key_here
# Generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# This key encrypts passwords and session cookies in the database
# IMPORTANT: Keep this secret and back it up - you cannot recover credentials without it

# === Database ===
DATABASE_URL=sqlite+aiosqlite:////data/sync.db
# SQLite database path (use 4 slashes for absolute paths in Docker)
# The database stores:
#   - User credentials (encrypted)
#   - Book mappings (ABS ↔ BookWyrm)
#   - Sync state and progress
```

#### User Configuration (Choose One Method)

**Method 1: Environment Variables (Recommended for single-user)**

```bash
# Default User - Auto-created on startup
DEFAULT_USER_USERNAME=myusername
DEFAULT_USER_ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
# Generate in Audiobookshelf: Settings > Account > Generate API Token

DEFAULT_USER_BOOKWYRM_USERNAME=mybookwyrmuser
DEFAULT_USER_BOOKWYRM_PASSWORD=MySecurePass123!
# Your BookWyrm login credentials
```

**Method 2: API Registration (Multi-user setup)**

See "User Management" section below for API usage.

#### Optional Variables

```bash
# === Sync Behavior ===
AUTO_ADD_BOOKS=true
# Automatically add books to BookWyrm when matched (default: true)
# If false, books require manual approval via API

PAUSE_DETECTION_MINUTES=2
# Minutes of inactivity before treating session as paused (default: 2)

MIN_PROGRESS_CHANGE=5
# Minimum progress % change to trigger sync (default: 5)

MAX_PROGRESS_CHANGE=25
# Maximum progress % change in single update (default: 25)
# Prevents accidental skips from triggering completion

BOOKWYRM_DAILY_LIMIT=20
# Maximum books to create per day (default: 20)
# BookWyrm rate limit to prevent spam

# === Timezone ===
SYNC_TIMEZONE=America/New_York
# IANA timezone for converting ABS timestamps to BookWyrm dates
# Used for start_date and finish_date fields
# Examples: America/New_York, Europe/London, Asia/Tokyo

# === Monitoring (Optional) ===
ENABLE_NTFY=false
NTFY_URL=https://ntfy.sh/your-topic-name
# Push notifications for book events (added, completed, errors)

ENABLE_WEBHOOKS=false
WEBHOOK_URL=https://your-webhook.com/endpoint
# Custom webhook for integration with other services

LOG_LEVEL=INFO
# Logging verbosity: DEBUG, INFO, WARNING, ERROR, CRITICAL
```

### User Management

#### Option 1: Default User (Recommended for single-user)

Add credentials to `.env` and the user will be created automatically on startup:

```bash
DEFAULT_USER_USERNAME=myusername
DEFAULT_USER_ABS_API_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
DEFAULT_USER_BOOKWYRM_USERNAME=mybookwyrmuser
DEFAULT_USER_BOOKWYRM_PASSWORD=MySecurePass123!
```

#### Option 2: API Registration (Multi-user setup)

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

#### Getting Your Audiobookshelf API Key

1. Open Audiobookshelf web interface
2. Navigate to **Settings** → **Account**
3. Click **"Generate API Token"**
4. Copy the token (starts with `eyJhbGciO...`)

**Note**: API tokens are preferred over passwords for security and don't require re-authentication.

---

## 🔧 How It Works

### Sync Flow

```
1. User plays audiobook in Audiobookshelf
2. Progress Poller (every 60s) detects progress changes
3. Service checks if book exists in BookWyrm:
   a. If NO → Match book by ISBN/ASIN → Create in BookWyrm → Add to reading shelf
   b. If YES → Update progress in BookWyrm
4. On completion (100% + finish date):
   a. Mark book as finished in BookWyrm
   b. Move to "read" shelf
   c. Set completion date from ABS
5. Sync state saved to database
```

### Book Matching Strategy

The service tries multiple strategies to match Audiobookshelf books to BookWyrm books:

1. **ISBN Match** (highest confidence)
   - Searches BookWyrm by ISBN-10 or ISBN-13
   - Exact match required

2. **ASIN Match** (high confidence)
   - Uses Amazon Standard Identification Number
   - Searches BookWyrm by ASIN

3. **Manual Mapping** (user-defined)
   - User explicitly maps ABS book → BookWyrm book
   - See "Manual Book Mapping" section below

4. **Future: Fuzzy Title+Author Match** (planned)
   - Fallback for books without ISBN/ASIN
   - Uses string similarity algorithms

### Progress Detection

The service tracks several signals to determine when to sync:

- **Progress Change**: >5% progress delta triggers update
- **Pause Detection**: 2+ minutes of inactivity
- **Completion Detection**: 100% progress + `finishedAt` timestamp
- **Rate Limiting**: Max 20 books created per day (BookWyrm limit)

### Database Schema

```
users
├─ id (primary key)
├─ username (Audiobookshelf username)
├─ abs_api_key (encrypted)
├─ bookwyrm_username
├─ bookwyrm_password (encrypted)
└─ bookwyrm_session_cookie (encrypted)

book_mappings
├─ id (primary key)
├─ user_id (foreign key)
├─ abs_library_item_id (UUID from Audiobookshelf)
├─ bookwyrm_book_id (BookWyrm book ID)
├─ bookwyrm_readthrough_id (BookWyrm reading session ID)
├─ created_at
└─ last_synced

sync_state
├─ id (primary key)
├─ user_id (foreign key)
├─ abs_library_item_id
├─ last_progress (0-100%)
├─ last_synced_at
└─ status (reading, paused, finished)
```

---

## 📚 Manual Book Mapping

When automatic book matching fails (no ISBN/ASIN match), you can manually create a mapping.

### When Do You Need Manual Mapping?

- Book exists in both systems but has different metadata
- Book missing ISBN/ASIN in Audiobookshelf
- You want to force a specific BookWyrm edition

### How to Create a Manual Mapping

**Step 1: Get the Audiobookshelf Library Item ID**

```bash
# Check logs for unmatched books
docker logs audiobook-sync | grep "No mapping found"

# Example output:
# No mapping found for book: Task Force Hammer (ID: dae3ab63-69e1-4634-84ce-64555c7129fe)
```

The ID is the UUID: `dae3ab63-69e1-4634-84ce-64555c7129fe`

**Step 2: Find the BookWyrm Book ID**

1. Search for the book on your BookWyrm instance
2. Open the book's page
3. Look at the URL: `https://bookwyrm.webbs.page/book/1894739`
4. The book ID is the number at the end: `1894739`

**Step 3: Create the Mapping**

Use the `manual_map_book.py` utility:

```bash
python3 manual_map_book.py <abs_library_item_id> <bookwyrm_book_id>
python3 manual_map_book.py dae3ab63-69e1-4634-84ce-64555c7129fe 1894739
```

**Output:**
```
✓ Successfully created manual mapping:
  Audiobookshelf: Task Force Hammer
  BookWyrm: Book ID 1894739
```

The next progress update will automatically sync to BookWyrm.

---

## 🖥️ CLI Commands

Abs2Wyrm provides comprehensive CLI commands for data management, import/export, and backup/restore operations. All commands support `--help` for detailed usage information.

### Overview

The CLI provides four main commands:

| Command | Purpose | Aliases |
|---------|---------|---------|
| `import-all-books` | Import finished audiobooks from Audiobookshelf to BookWyrm | `import`, `sync` |
| `export` | Export book mappings and sync history | `dump`, `exp`, `export-data` |
| `backup` | Create database backups with retention management | `bak` |
| `restore` | Restore database from backup with safety checks | `rest` |

### Running CLI Commands

**Inside Docker (Recommended):**
```bash
# Show all available commands
docker exec -it audiobook-sync python -m src.cli --help

# Show help for specific command
docker exec -it audiobook-sync python -m src.cli import-all-books --help

# Run a command
docker exec -it audiobook-sync python -m src.cli export --type mappings --output /data/mappings.json
```

**Direct Python (Development):**
```bash
# Activate virtual environment
source venv/bin/activate

# Run commands
python -m src.cli --help
python -m src.cli import-all-books --dry-run
```

---

### Command Reference

#### import-all-books - Import Finished Books

Import finished audiobooks from Audiobookshelf to BookWyrm with automatic book matching and creation.

**Basic Usage:**
```bash
# Import all finished books from last year (default)
docker exec -it audiobook-sync python -m src.cli import-all-books

# Import for specific user
docker exec -it audiobook-sync python -m src.cli import-all-books --user-id 1

# Preview what would be imported (no changes)
docker exec -it audiobook-sync python -m src.cli import-all-books --dry-run
```

**Advanced Options:**
```bash
# Import from different time periods
docker exec -it audiobook-sync python -m src.cli import-all-books --period month
docker exec -it audiobook-sync python -m src.cli import-all-books --period year
docker exec -it audiobook-sync python -m src.cli import-all-books --period all

# Force re-import of already mapped books
docker exec -it audiobook-sync python -m src.cli import-all-books --force

# Backfill progress for existing mappings
docker exec -it audiobook-sync python -m src.cli import-all-books --backfill-progress

# Combine options
docker exec -it audiobook-sync python -m src.cli import-all-books --user-id 1 --period all --force --verbose
```

**Options:**
- `--user-id <id>` - Import for specific user ID (default: first user in database)
- `--period <period>` - Time period filter: `year`, `month`, or `all` (default: year)
- `--force` - Force re-import of already mapped books
- `--backfill-progress` - Update progress for books that are already mapped
- `--dry-run` - Preview import without making changes
- `--verbose` - Enable detailed logging

**Aliases:** Can also be invoked as `import` or `sync`

**How It Works:**
1. Fetches finished books from Audiobookshelf for the specified period
2. Checks which books already have mappings in the database
3. For unmapped books: attempts to match using ISBN/ASIN or creates new book in BookWyrm
4. Syncs completion status and finish dates to BookWyrm
5. Shows summary report with success/failure counts

**Requirements:**
- `ENABLE_BOOK_CREATE=true` must be set in `.env` to create new books
- User must exist in database with valid credentials
- Audiobookshelf books should have metadata (title, author, ISBN recommended)

---

#### export - Export Data

Export book mappings, sync history, and statistics to JSON or CSV format.

**Basic Usage:**
```bash
# Export book mappings (default)
docker exec -it audiobook-sync python -m src.cli export --output /data/mappings.json

# Export sync history
docker exec -it audiobook-sync python -m src.cli export --type sync-history --output /data/sync.json

# Export statistics
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/stats.json

# Export everything
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/
```

**Format Options:**
```bash
# Export to CSV format (mappings and sync-history only)
docker exec -it audiobook-sync python -m src.cli export --type mappings --format csv --output /data/mappings.csv

# Export to JSON (default, all types supported)
docker exec -it audiobook-sync python -m src.cli export --type mappings --format json --output /data/mappings.json
```

**Options:**
- `--type <type>` - Data type to export (default: `mappings`)
  - `mappings` - Book mappings (ABS ↔ BookWyrm relationships)
  - `sync-history` - Sync operation logs with success/failure status
  - `stats` - Aggregate statistics (user counts, success rates, etc.)
  - `all` - Export all data types to separate files
- `--format <format>` - Output format: `json` or `csv` (default: json)
  - JSON: All data types supported
  - CSV: Only `mappings` and `sync-history` supported
- `--output, -o` - Output file path (default: export.json)
  - For `--type all`: specify a directory or base filename
- `--verbose` - Enable detailed logging

**Aliases:** `dump`, `exp`, `export-data`

**Export Data Structures:**

*Mappings (JSON):*
```json
{
  "export_type": "mappings",
  "count": 47,
  "mappings": [
    {
      "id": 1,
      "user_id": 1,
      "abs_library_item_id": "abc-123-def",
      "bookwyrm_book_id": 1894739,
      "confidence_score": 1.0,
      "is_manual": false,
      "created_at": "2026-02-15T10:30:00Z"
    }
  ]
}
```

*Statistics (JSON):*
```json
{
  "generated_at": "2026-03-04T12:00:00Z",
  "users": {"total": 2},
  "mappings": {"total": 47, "manual": 3, "automatic": 44},
  "sync_history": {
    "total_operations": 150,
    "successful": 145,
    "failed": 5,
    "success_rate": 96.67
  }
}
```

**Use Cases:**
- Backup mappings before major changes
- Analyze sync success rates and troubleshoot failures
- Export data for external analysis or migration
- Generate reports for monitoring and auditing

---

#### backup - Create Database Backups

Create SQLite database backups with automatic timestamping, retention management, and integrity verification.

**Basic Usage:**
```bash
# Create backup in default directory (./data/backups)
docker exec -it audiobook-sync python -m src.cli backup

# Create backup in custom location
docker exec -it audiobook-sync python -m src.cli backup --output /data/my-backups

# Preview backup without creating (dry-run)
docker exec -it audiobook-sync python -m src.cli backup --dry-run
```

**Retention Management:**
```bash
# Create backup with custom retention (default: 7 days)
docker exec -it audiobook-sync python -m src.cli backup --retention-days 30

# Create backup without cleanup
docker exec -it audiobook-sync python -m src.cli backup --no-cleanup
```

**Scheduled Backups:**
```bash
# Run backup every hour (daemon mode)
docker exec -it audiobook-sync python -m src.cli backup --schedule hourly

# Run backup daily
docker exec -it audiobook-sync python -m src.cli backup --schedule daily

# Run backup weekly
docker exec -it audiobook-sync python -m src.cli backup --schedule weekly
```

**Options:**
- `--output, -o` - Backup directory path (default: ./data/backups)
- `--retention-days <days>` - Number of days to retain old backups (default: 7)
- `--schedule <interval>` - Run in scheduled mode: `hourly`, `daily`, or `weekly`
- `--no-cleanup` - Skip automatic cleanup of old backups
- `--dry-run` - Preview backup without creating files
- `--verbose` - Enable detailed logging

**Aliases:** `bak`

**Backup File Format:**
- Files are named: `abs2wyrm_backup_YYYYMMDD_HHMMSS_microseconds.db`
- Example: `abs2wyrm_backup_20260304_143022_123456.db`
- All backups include integrity verification using SQLite PRAGMA checks

**Features:**
- **Automatic timestamping** - Each backup has unique timestamp
- **Integrity verification** - Uses SQLite `integrity_check` PRAGMA
- **Retention cleanup** - Automatically removes backups older than retention period
- **Scheduled mode** - Runs continuously with SIGINT/SIGTERM handling
- **Metadata preservation** - Copies file timestamps and permissions

**Recommended Workflow:**
```bash
# 1. One-time backup before major changes
docker exec -it audiobook-sync python -m src.cli backup

# 2. Scheduled daily backups with 30-day retention (in docker-compose.yml)
services:
  backup-scheduler:
    image: audiobook-sync:latest
    command: python -m src.cli backup --schedule daily --retention-days 30
    volumes:
      - ./data:/data
```

---

#### restore - Restore from Backup

Restore database from backup with integrity verification, safety backups, and explicit confirmation prompts.

**Basic Usage:**
```bash
# List available backups
docker exec -it audiobook-sync python -m src.cli restore --list

# Restore from specific backup (with confirmation prompt)
docker exec -it audiobook-sync python -m src.cli restore abs2wyrm_backup_20260304_143022_123456.db

# Restore with absolute path
docker exec -it audiobook-sync python -m src.cli restore /data/backups/abs2wyrm_backup_20260304_143022_123456.db

# Force restore without confirmation (DANGEROUS)
docker exec -it audiobook-sync python -m src.cli restore abs2wyrm_backup_20260304_143022_123456.db --force
```

**Safety Options:**
```bash
# Verify backup integrity without restoring
docker exec -it audiobook-sync python -m src.cli restore abs2wyrm_backup_20260304_143022_123456.db --verify-only

# Restore without creating safety backup (NOT recommended)
docker exec -it audiobook-sync python -m src.cli restore backup.db --no-safety-backup

# Search for backup in custom directory
docker exec -it audiobook-sync python -m src.cli restore backup.db --backup-dir /custom/path
```

**Options:**
- `<backup_file>` - **Required** - Path to backup file (absolute or relative to --backup-dir)
- `--backup-dir <path>` - Directory to search for backups (default: ./data/backups)
- `--list` - List all available backups with timestamps and sizes
- `--verify-only` - Only verify backup integrity without restoring
- `--force` - Skip confirmation prompts (DANGEROUS - use with caution)
- `--no-safety-backup` - Skip creating safety backup of current database
- `--verbose` - Enable detailed logging

**Aliases:** `rest`

**Safety Features:**
- **Backup integrity verification** - Runs SQLite `integrity_check` and `quick_check` before restore
- **Safety backup creation** - Automatically backs up current database before restore
- **Explicit confirmation** - Requires typing "yes" to confirm destructive operation
- **Post-restore verification** - Verifies restored database integrity

**Restore Process:**
1. Verify backup file exists and has valid structure
2. Run SQLite integrity checks on backup file
3. Prompt for confirmation (unless `--force` used)
4. Create safety backup of current database (unless `--no-safety-backup`)
5. Copy backup file to database location
6. Verify restored database integrity
7. Report success or failure

**Example Output:**
```
$ docker exec -it audiobook-sync python -m src.cli restore --list

Available backups:
--------------------------------------------------------------------------------
1. abs2wyrm_backup_20260304_143022_123456.db
   Size: 2048.5 KB | Modified: 2026-03-04T14:30:22

2. abs2wyrm_backup_20260303_120000_654321.db
   Size: 2040.2 KB | Modified: 2026-03-03T12:00:00
```

**Warning:**
Restore is a **destructive operation** that replaces your current database. Always:
- Verify backup integrity first with `--verify-only`
- Let the tool create a safety backup (don't use `--no-safety-backup`)
- Test restores in development before using in production

---

### Common CLI Workflows

**Initial Setup - Backfill Historical Data:**
```bash
# 1. Create backup before import
docker exec -it audiobook-sync python -m src.cli backup

# 2. Preview import
docker exec -it audiobook-sync python -m src.cli import-all-books --period all --dry-run

# 3. Run actual import
docker exec -it audiobook-sync python -m src.cli import-all-books --period all --verbose

# 4. Export results for verification
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/import-stats.json
```

**Regular Maintenance:**
```bash
# Weekly: Export mappings for backup
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/weekly-export/

# Daily: Create database backup
docker exec -it audiobook-sync python -m src.cli backup --retention-days 30

# Monthly: Export statistics for analysis
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/monthly-stats.json
```

**Disaster Recovery:**
```bash
# 1. List available backups
docker exec -it audiobook-sync python -m src.cli restore --list

# 2. Verify backup integrity
docker exec -it audiobook-sync python -m src.cli restore backup.db --verify-only

# 3. Restore from backup
docker exec -it audiobook-sync python -m src.cli restore backup.db

# 4. Verify data
docker exec -it audiobook-sync python -m src.cli export --type stats
```

**Migration to New Server:**
```bash
# On old server:
docker exec -it audiobook-sync python -m src.cli backup --output /data/migration-backup.db
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/migration-export/

# On new server:
docker exec -it audiobook-sync python -m src.cli restore /data/migration-backup.db --force

# Verify migration
docker exec -it audiobook-sync python -m src.cli export --type stats
```

---

## 📦 Bulk Sync & Validation Tools

### Validating Audiobookshelf Metadata

Before syncing books, it's recommended to validate your Audiobookshelf library metadata to ensure books have the required fields for successful syncing.

**What the validator checks:**

- **ERROR level** (blocks sync):
  - Missing title or author
  - Invalid duration (≤0 or missing)
  - Invalid ISBN format
- **WARNING level** (may affect matching):
  - Missing ISBN (will use fuzzy matching)
  - Missing cover image
  - Missing description
- **INFO level** (nice to have):
  - Missing subtitle, publisher, or publication year

**Auto-fix workflow** (enabled by default):

1. **ABS Quick Match** - Fetches metadata from Audible, Google Books, iTunes, OpenLibrary, Audnexus, Fantlab
2. **ABS Rescan** - Re-scans audiobook files if admin user (doesn't work for single-file audiobooks)
3. **External ISBN Lookup** - Queries OpenLibrary and Google Books APIs for missing data

**Run from outside Docker (recommended):**

```bash
# Show help and all available options
./scripts/validate_abs_metadata.sh --help

# Validate and auto-fix all issues (recommended)
./scripts/validate_abs_metadata.sh

# Validate only, don't auto-fix
./scripts/validate_abs_metadata.sh --no-auto-fix

# Validate specific user
./scripts/validate_abs_metadata.sh --user-id=1

# Validate specific library
./scripts/validate_abs_metadata.sh --library-id=abc123
```

**Run directly with docker exec:**

```bash
# Show help
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py --help

# One-line validation with auto-fix
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py

# Validate only, no auto-fix
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py --no-auto-fix

# Or enter container shell first
docker exec -it audiobook-sync bash
python /app/scripts/validate_abs_metadata.py
```

**Output example:**

```
🔍 Scanning Audiobookshelf library for metadata issues...

📊 Scan Results:
   Total books scanned: 125
   Issues found: 8
   ├─ ERROR:   3
   ├─ WARNING: 4
   └─ INFO:    1

🔧 Auto-fix enabled. Attempting to fix issues...

✓ Fixed: The Wandering Inn (duration updated from ABS Quick Match)
✓ Fixed: He Who Fights With Monsters (ISBN added from Google Books)
⚠ Could not fix: Some Book Title (no ISBN available for lookup)

📋 Summary:
   Fixed: 2/3 ERROR issues
   Remaining: 1 ERROR, 4 WARNING, 1 INFO

⚠ Unfixed ERROR issues detected. Fix these before syncing:
   1. Some Book Title (ID: abc-123) - Missing author
```

**Exit codes:**
- `0` - All ERROR issues fixed or none found
- `1` - Unfixed ERROR issues remain (blocks sync)

### Syncing Finished Audiobooks

Use the bulk sync script to backfill finished books from Audiobookshelf to BookWyrm. This is useful when you first set up the service or want to catch up on historical reading data.

**Important**: Before running bulk sync, validate your metadata first (see above).

**Features:**
- Automatically creates books in BookWyrm if they don't exist (when `ENABLE_BOOK_CREATE=true` and `BOOK_CREATE_APPROVAL_MODE=none`)
- Respects daily rate limits (max 20 books created per day)
- Secondary fuzzy matching prevents duplicate book creation
- Preserves finish dates from Audiobookshelf
- Shows detailed progress and summary

**Run from outside Docker (recommended):**

```bash
# Show help and all available options
./scripts/sync_finished_books.sh --help

# Sync books finished in last year (default)
./scripts/sync_finished_books.sh

# Sync books finished in last month
./scripts/sync_finished_books.sh --period=month

# Sync ALL finished books ever (skips already-synced books automatically)
./scripts/sync_finished_books.sh --period=all

# Preview what would happen (dry-run, no changes)
./scripts/sync_finished_books.sh --dry-run

# Skip confirmation prompt
./scripts/sync_finished_books.sh --force

# Sync specific user
./scripts/sync_finished_books.sh --user-id=1
```

**Run directly with docker exec:**

```bash
# Show help
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --help

# One-line sync with default period (year)
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py

# Sync last month
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --period=month

# Sync all books (skips already-synced books automatically)
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --period=all

# Preview mode (dry-run)
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --dry-run

# Force sync without confirmation
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --force

# Or enter container shell first
docker exec -it audiobook-sync bash
python /app/scripts/sync_finished_books.py --period=year --force
```

**Output example:**

```
🔍 Finding finished books from Audiobookshelf...

📊 Summary:
   User: myusername
   Period: Last year (since 2025-02-21)
   Finished books found: 47
   Already synced: 42
   Need sync: 5

📚 Books to sync:
   1. Project Hail Mary by Andy Weir (finished: 2026-01-15)
   2. The Wandering Inn, Vol. 1 by pirateaba (finished: 2026-02-03)
   3. He Who Fights With Monsters by Shirtaloon (finished: 2026-02-10)
   4. Dungeon Crawler Carl by Matt Dinniman (finished: 2026-02-14)
   5. Beware of Chicken by Casualfarmer (finished: 2026-02-18)

⚠ This will:
   • Create books in BookWyrm if they don't exist
   • Mark them as finished with dates from Audiobookshelf
   • Add them to your "read" shelf

Continue? [y/N]: y

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📖 Syncing: Project Hail Mary
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

✓ Found in BookWyrm (ID: 1894739)
✓ Created mapping
✓ Marked as finished (2026-01-15)
✓ Added to "read" shelf

[Progress: 1/5 books]
...
```

**Configuration required for automatic book creation:**

Add to your `.env` file:

```bash
# Enable automatic book creation in BookWyrm
ENABLE_BOOK_CREATE=true

# Auto-approve book creation (no manual approval needed)
BOOK_CREATE_APPROVAL_MODE=none
```

**Important notes:**

- Run validation first to ensure metadata quality
- Books without title/author will be skipped (ERROR level)
- Books without ISBN will use fuzzy matching (may create duplicates if match confidence is low)
- Secondary fuzzy match at 0.6 threshold prevents most duplicates
- Rate limit: Max 20 books created per day (BookWyrm API limit)
- If a book fails to create, check TROUBLESHOOT.md for debugging

**Recommended workflow:**

```bash
# 1. Validate metadata first
./scripts/validate_abs_metadata.sh

# 2. Preview sync to see what would happen
./scripts/sync_finished_books.sh --dry-run

# 3. Run actual sync
./scripts/sync_finished_books.sh

# 4. Check logs if any issues
docker logs audiobook-sync | tail -100
```

---

## 🐳 Docker Operations

### Container Management

```bash
# Start service
docker-compose up -d

# Check if container is running
docker ps | grep audiobook-sync

# View logs (real-time)
docker-compose logs -f audiobook-sync

# View recent logs (last 100 lines)
docker logs audiobook-sync --tail 100

# Restart service
docker-compose restart audiobook-sync

# Stop service
docker-compose down

# Rebuild and restart
docker-compose up -d --build
```

### Running Scripts Inside Docker

All management scripts can be run directly using `docker exec`:

```bash
# Validate Audiobookshelf metadata
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py

# Sync finished books (last year)
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py

# Enter container shell for manual operations
docker exec -it audiobook-sync bash

# Inside container, you have access to:
# - /app/scripts/ - All management scripts
# - /data/ - Database and persistent data
# - All Python dependencies pre-installed
```

### Accessing the Database

```bash
# Enter container
docker exec -it audiobook-sync bash

# Open SQLite database
sqlite3 /data/sync.db

# Example queries:
# List all users
SELECT id, username, bookwyrm_username FROM users;

# List all book mappings
SELECT u.username, b.abs_library_item_id, b.bookwyrm_book_id
FROM book_mappings b
JOIN users u ON b.user_id = u.id;

# List sync state
SELECT u.username, s.abs_library_item_id, s.last_progress, s.status
FROM sync_state s
JOIN users u ON s.user_id = u.id;
```

### Environment Variables

All scripts run inside Docker inherit environment variables from `.env` file via `docker-compose.yml`. Key variables:

```bash
# Required for scripts to work:
DATABASE_URL=sqlite+aiosqlite:///data/sync.db
ENCRYPTION_KEY=your_key_here
BOOKWYRM_DOMAIN=bookwyrm.social
ABS_URL=https://audiobook.webbs.page

# Required for book creation:
ENABLE_BOOK_CREATE=true
BOOK_CREATE_APPROVAL_MODE=none

# Optional but recommended:
BOOKWYRM_DAILY_LIMIT=20
SYNC_TIMEZONE=America/New_York
```

If running scripts directly (not via shell wrapper), these are already set in the container environment.

### Logs and Debugging

```bash
# View all logs
docker logs audiobook-sync

# Search logs for errors
docker logs audiobook-sync | grep -i error

# Search logs for specific book
docker logs audiobook-sync | grep "Book Title"

# Follow logs in real-time
docker logs audiobook-sync -f

# Export logs to file
docker logs audiobook-sync > sync.log 2>&1
```

---

## 🔧 Development

See **[AGENTS.md](AGENTS.md)** for comprehensive coding guidelines.

### Setup Development Environment

```bash
# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install -r requirements-dev.txt

# Install pre-commit hooks
pre-commit install

# Run all checks (formatting, linting, type checking, tests)
black --check src/ tests/ && \
mypy src/ && \
flake8 src/ tests/ && \
pytest --cov=src --cov-report=html

# Start development server
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### Running Tests

See **[AGENTS.md](AGENTS.md)** for detailed test commands.

```bash
# All tests
pytest

# Unit tests only
pytest tests/unit/

# Integration tests (requires running ABS + BookWyrm)
pytest tests/integration/ -v

# E2E tests (requires full stack)
pytest tests/e2e/ -v --e2e

# Specific test
pytest tests/unit/test_book_matcher.py::test_match_by_isbn -v

# With coverage report
pytest --cov=src --cov-report=html
open htmlcov/index.html
```

---

## 🎓 Technical Documentation

For developers and system architects:

- **[ARCHITECTURE.md](ARCHITECTURE.md)** - System design, component interactions, data flow
- **[AGENTS.md](AGENTS.md)** - Development guidelines, testing strategy, code standards
- **[DEPLOYMENT.md](DEPLOYMENT.md)** - Production deployment with Docker Compose
- **[TROUBLESHOOT.md](TROUBLESHOOT.md)** - Debugging guide and known issues

---

## 🔐 Security

- ✅ **Encrypted credentials**: All passwords and session cookies encrypted with Fernet (AES-128)
- ✅ **No secrets in git**: `.env` files excluded via `.gitignore`
- ✅ **CSRF protection**: All BookWyrm POST requests include CSRF tokens
- ✅ **Rate limiting**: Built-in throttling to respect BookWyrm API limits
- ✅ **Input validation**: Pydantic schemas validate all API inputs
- ✅ **SSRF protection**: URL validation prevents internal network access
- ✅ **Pre-commit hooks**: Detect secrets, private keys, and security issues before commit

**Important**: Keep your `ENCRYPTION_KEY` secret and backed up. You cannot recover encrypted credentials without it.

---

## 📊 Monitoring

### Health Endpoints

```bash
# Health check (simple up/down)
curl http://localhost:8000/health
# Response: {"status": "healthy"}

# Detailed status (database, connections)
curl http://localhost:8000/status
# Response: {
#   "status": "healthy",
#   "database": "connected",
#   "version": "1.0.0"
# }

# Prometheus metrics (for Grafana)
curl http://localhost:8000/metrics
```

### ntfy Notifications (Optional)

Configure push notifications for important events:

```bash
# In .env
ENABLE_NTFY=true
NTFY_URL=https://ntfy.sh/your-unique-topic-name
```

Notifications sent for:
- 📗 **Book added** - New book matched and added to BookWyrm
- ✅ **Book completed** - Reading finished, moved to "read" shelf
- ⚠️ **Sync failures** - BookWyrm API errors, authentication issues
- 🔐 **Authentication errors** - Login failures, expired sessions

Subscribe to notifications:
- **Mobile**: Install ntfy app ([iOS](https://apps.apple.com/app/ntfy/id1625396347) / [Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy))
- **Web**: Visit `https://ntfy.sh/your-unique-topic-name`
- **Desktop**: `ntfy subscribe your-unique-topic-name`

### Webhooks (Optional)

Send events to custom endpoints for integration with other services:

```bash
# In .env
ENABLE_WEBHOOKS=true
WEBHOOK_URL=https://your-webhook-endpoint.com/sync-events
```

Event types:
- `book.added` - New book matched and added to BookWyrm
- `book.completed` - Book finished
- `progress.updated` - Progress synced to BookWyrm
- `sync.failed` - Sync operation failed

Example payload:
```json
{
  "event": "book.completed",
  "timestamp": "2026-02-19T15:30:00Z",
  "user": "myusername",
  "book": {
    "title": "Project Hail Mary",
    "author": "Andy Weir",
    "abs_id": "dae3ab63-69e1-4634-84ce-64555c7129fe",
    "bookwyrm_id": 1894739
  }
}
```

---

## 🤝 Contributing

Contributions welcome! See **[AGENTS.md](AGENTS.md)** for coding guidelines.

### Code Quality Standards

- **Formatting**: Black (line length 88)
- **Type Checking**: mypy with strict mode
- **Linting**: flake8 + ruff
- **Testing**: pytest with >80% coverage
- **Documentation**: Google-style docstrings
- **Pre-commit hooks**: Automatically enforce standards

### Before Submitting PR

```bash
# Run all checks
pre-commit run --all-files

# Ensure tests pass
pytest --cov=src --cov-report=term-missing

# Update TROUBLESHOOT.md if fixing bugs
# Include: Symptom, Root Cause, Solution, Status
```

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

## 📞 Support & Troubleshooting

- **Known Issues**: See **[TROUBLESHOOT.md](TROUBLESHOOT.md)** for common problems and fixes
- **Deployment Guide**: See **[DEPLOYMENT.md](DEPLOYMENT.md)** for production setup
- **Architecture**: See **[ARCHITECTURE.md](ARCHITECTURE.md)** for system design
- **GitHub Issues**: Report bugs or request features

### Common Issues

**Authentication Failures**
- Check BookWyrm credentials in `.env`
- Verify BookWyrm Anubis DDoS protection bypass is working
- Check logs: `docker logs audiobook-sync | grep -i auth`

**Books Not Syncing**
- Run validation script first: `./scripts/validate_abs_metadata.sh`
- Verify book has ISBN or ASIN in Audiobookshelf metadata (or enable fuzzy matching)
- Check if book has required fields (title, author, valid duration)
- Check daily rate limit (max 20 books/day)
- Verify `ENABLE_BOOK_CREATE=true` and `BOOK_CREATE_APPROVAL_MODE=none` in `.env`
- Create manual mapping if auto-match fails
- Check logs: `docker logs audiobook-sync -f`

**Progress Not Updating**
- Verify progress change exceeds `MIN_PROGRESS_CHANGE` (default 5%)
- Check for pause detection timeout (default 2 minutes)
- Verify book mapping exists in database

---

## 🗺️ Roadmap

### Current Release (v1.0) - ✅ Implemented

- ✅ Real-time progress sync via polling (60s interval)
- ✅ Multi-user support with encrypted credentials
- ✅ Automatic book matching by ISBN/ASIN
- ✅ Manual mapping utility for unmatched books
- ✅ BookWyrm Anubis DDoS protection bypass
- ✅ Start date and finish date preservation
- ✅ Cover image upload from Audiobookshelf
- ✅ Rate limiting (20 books/day)
- ✅ Comprehensive logging and error handling
- ✅ **Automatic book creation** in BookWyrm for niche/self-published audiobooks
- ✅ **Metadata validation** script with auto-fix workflow (ABS Quick Match, rescan, external ISBN lookup)
- ✅ **Bulk sync utility** for backfilling finished books

### Planned Enhancements (v2.0)

- [ ] **Web Dashboard UI** - View sync status, manage mappings
- [ ] **WebSocket Support** - Real-time sync instead of polling
- [ ] **Two-way Sync** - BookWyrm → Audiobookshelf progress updates
- [ ] **Review Sync** - Copy ratings/reviews between platforms
- [ ] **Custom Shelf Mapping** - Map ABS collections to BookWyrm shelves
- [ ] **Import/Export Utilities** - Backup and restore mappings
- [ ] **Prometheus Metrics** - Detailed monitoring for Grafana
- [ ] **Health Check Dashboard** - Real-time service status

### Future Considerations

- [ ] Machine learning for book matching confidence
- [ ] Support for additional platforms (Calibre, Plex)
- [ ] GraphQL API for advanced integrations
- [ ] Mobile app for manual mapping on-the-go

---

**Ready to deploy?** See **[DEPLOYMENT.md](DEPLOYMENT.md)** for production setup instructions!

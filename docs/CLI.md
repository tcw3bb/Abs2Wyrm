# CLI Reference

## Commands

| Command | Purpose | Aliases |
|---------|---------|---------|
| `import-all-books` | Backfill finished books from Audiobookshelf | `import`, `sync` |
| `export` | Export mappings, history, statistics | `dump`, `exp`, `export-data` |
| `backup` | Create database backups | `bak` |
| `restore` | Restore from backup | `rest` |

## Running Commands

**Inside Docker (recommended):**
```bash
docker exec -it audiobook-sync python -m src.cli --help
docker exec -it audiobook-sync python -m src.cli import-all-books --help
docker exec -it audiobook-sync python -m src.cli export --type mappings --output /data/mappings.json
```

**Direct Python (development):**
```bash
source venv/bin/activate
python -m src.cli --help
python -m src.cli import-all-books --dry-run
```

## import-all-books

Import finished audiobooks from Audiobookshelf to BookWyrm.

### Basic Usage
```bash
# Import from last year (default)
docker exec -it audiobook-sync python -m src.cli import-all-books

# Import for specific user
docker exec -it audiobook-sync python -m src.cli import-all-books --user-id 1

# Preview (no changes)
docker exec -it audiobook-sync python -m src.cli import-all-books --dry-run
```

### Options
- `--user-id <id>` - Import for specific user (default: first user in database)
- `--period <period>` - Time filter: `year`, `month`, or `all` (default: year)
- `--force` - Re-import already mapped books
- `--backfill-progress` - Update progress for existing mappings
- `--dry-run` - Preview without changes
- `--verbose` - Detailed logging

### How it Works
1. Fetch finished books from Audiobookshelf for period
2. Check which books already have mappings
3. For unmapped: match by ISBN/ASIN or create new
4. Sync completion status and finish dates
5. Show summary report

### Requirements
- `ENABLE_BOOK_CREATE=true` in `.env`
- User exists with valid credentials
- Audiobookshelf books have metadata (title, author, ISBN recommended)

---

## export

Export mappings, sync history, and statistics.

### Basic Usage
```bash
# Export mappings (default)
docker exec -it audiobook-sync python -m src.cli export --output /data/mappings.json

# Export history
docker exec -it audiobook-sync python -m src.cli export --type sync-history --output /data/sync.json

# Export stats
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/stats.json

# Export all types
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/
```

### Options
- `--type <type>` - Data type (default: `mappings`)
  - `mappings` - Book relationships
  - `sync-history` - Operation logs
  - `stats` - Aggregate statistics
  - `all` - All types to separate files
- `--format <format>` - Output format: `json` or `csv` (default: json)
  - JSON: all types supported
  - CSV: mappings and sync-history only
- `--output, -o` - Output file path (default: export.json)
- `--verbose` - Detailed logging

### Output Structures

**Mappings (JSON):**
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

**Statistics (JSON):**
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

### Use Cases
- Backup mappings before major changes
- Analyze success rates, troubleshoot failures
- Export for external analysis or migration
- Generate reports

---

## backup

Create SQLite database backups with retention management.

### Basic Usage
```bash
# Create backup (default: ./data/backups)
docker exec -it audiobook-sync python -m src.cli backup

# Custom location
docker exec -it audiobook-sync python -m src.cli backup --output /data/my-backups

# Preview (no create)
docker exec -it audiobook-sync python -m src.cli backup --dry-run
```

### Options
- `--output, -o` - Backup directory (default: ./data/backups)
- `--retention-days <days>` - Keep backups this long (default: 7)
- `--schedule <interval>` - Scheduled mode: `hourly`, `daily`, `weekly`
- `--no-cleanup` - Skip cleanup of old backups
- `--dry-run` - Preview without creating
- `--verbose` - Detailed logging

### Scheduled Backups
```bash
docker exec -it audiobook-sync python -m src.cli backup --schedule daily --retention-days 30
```

### File Format
- Format: `abs2wyrm_backup_YYYYMMDD_HHMMSS_microseconds.db`
- All backups verified using SQLite PRAGMA checks

### Features
- Automatic timestamping (unique per backup)
- Integrity verification (SQLite integrity_check)
- Retention cleanup (removes old backups automatically)
- Metadata preservation

---

## restore

Restore database from backup.

### Basic Usage
```bash
# List available backups
docker exec -it audiobook-sync python -m src.cli restore --list

# Restore from specific backup
docker exec -it audiobook-sync python -m src.cli restore abs2wyrm_backup_20260304_143022_123456.db

# Force restore (DANGEROUS - skips confirmation)
docker exec -it audiobook-sync python -m src.cli restore backup.db --force
```

### Options
- `<backup_file>` - Path to backup (absolute or relative to --backup-dir)
- `--backup-dir <path>` - Backup search directory (default: ./data/backups)
- `--list` - List all available backups
- `--verify-only` - Verify without restoring
- `--force` - Skip confirmation (DANGEROUS)
- `--no-safety-backup` - Skip creating safety backup (NOT recommended)
- `--verbose` - Detailed logging

### Safety Features
- Backup integrity verification (integrity_check + quick_check)
- Automatic safety backup of current database
- Explicit confirmation required
- Post-restore verification

### Restore Process
1. Verify backup file exists and is valid
2. Run SQLite integrity checks
3. Prompt for confirmation (unless `--force`)
4. Create safety backup of current database
5. Copy backup to database location
6. Verify restored database
7. Report result

### Example
```bash
$ docker exec -it audiobook-sync python -m src.cli restore --list

Available backups:
1. abs2wyrm_backup_20260304_143022_123456.db
   Size: 2048.5 KB | Modified: 2026-03-04T14:30:22

2. abs2wyrm_backup_20260303_120000_654321.db
   Size: 2040.2 KB | Modified: 2026-03-03T12:00:00
```

---

## Common Workflows

### Initial Setup - Backfill Historical Data
```bash
# 1. Backup first
docker exec -it audiobook-sync python -m src.cli backup

# 2. Preview import
docker exec -it audiobook-sync python -m src.cli import-all-books --period all --dry-run

# 3. Run import
docker exec -it audiobook-sync python -m src.cli import-all-books --period all --verbose

# 4. Export stats
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/import-stats.json
```

### Regular Maintenance
```bash
# Weekly: Export all data
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/weekly-export/

# Daily: Create backup
docker exec -it audiobook-sync python -m src.cli backup --retention-days 30

# Monthly: Export stats
docker exec -it audiobook-sync python -m src.cli export --type stats --output /data/monthly-stats.json
```

### Disaster Recovery
```bash
# 1. List backups
docker exec -it audiobook-sync python -m src.cli restore --list

# 2. Verify backup
docker exec -it audiobook-sync python -m src.cli restore backup.db --verify-only

# 3. Restore
docker exec -it audiobook-sync python -m src.cli restore backup.db

# 4. Verify data
docker exec -it audiobook-sync python -m src.cli export --type stats
```

### Migration to New Server
```bash
# Old server:
docker exec -it audiobook-sync python -m src.cli backup --output /data/migration-backup.db
docker exec -it audiobook-sync python -m src.cli export --type all --output /data/migration-export/

# New server:
docker exec -it audiobook-sync python -m src.cli restore /data/migration-backup.db --force

# Verify:
docker exec -it audiobook-sync python -m src.cli export --type stats
```

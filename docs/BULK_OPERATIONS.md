# Bulk Operations & Validation

## Validate Audiobookshelf Metadata

Before syncing, validate your Audiobookshelf library metadata. This catches issues that would prevent successful syncing.

### What it checks

**ERROR level** (blocks sync):
- Missing title or author
- Invalid duration (≤0 or missing)
- Invalid ISBN format

**WARNING level** (may affect matching):
- Missing ISBN (uses fuzzy matching)
- Missing cover image
- Missing description

**INFO level** (nice to have):
- Missing subtitle, publisher, or publication year

### Auto-fix workflow

1. **ABS Quick Match** - Fetches metadata from Audible, Google Books, iTunes, OpenLibrary, Audnexus, Fantlab
2. **ABS Rescan** - Re-scans audiobook files (if admin user; doesn't work for single-file audiobooks)
3. **External ISBN Lookup** - Queries OpenLibrary and Google Books APIs

### Run validation

**From outside Docker (recommended):**
```bash
# Show help
./scripts/validate_abs_metadata.sh --help

# Validate and auto-fix
./scripts/validate_abs_metadata.sh

# Validate only (no auto-fix)
./scripts/validate_abs_metadata.sh --no-auto-fix

# Specific user
./scripts/validate_abs_metadata.sh --user-id=1

# Specific library
./scripts/validate_abs_metadata.sh --library-id=abc123
```

**Using docker exec:**
```bash
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py

# With options
docker exec -it audiobook-sync python /app/scripts/validate_abs_metadata.py --no-auto-fix
```

### Example output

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

### Exit codes
- `0` - All ERROR issues fixed or none found
- `1` - Unfixed ERROR issues remain (blocks sync)

---

## Backfill Finished Books

Use the bulk sync script to import finished books from Audiobookshelf to BookWyrm. Useful for initial setup or catching up on historical data.

**Important:** Validate metadata first (see above).

### Features
- Auto-create books in BookWyrm if missing (requires `ENABLE_BOOK_CREATE=true`)
- Respects daily rate limits (max 20 books/day)
- Secondary fuzzy matching prevents duplicates
- Preserves finish dates from Audiobookshelf
- Shows detailed progress and summary

### Run backfill

**From outside Docker (recommended):**
```bash
# Show help
./scripts/sync_finished_books.sh --help

# Sync last year (default)
./scripts/sync_finished_books.sh

# Sync last month
./scripts/sync_finished_books.sh --period=month

# Sync ALL finished books
./scripts/sync_finished_books.sh --period=all

# Preview only (no changes)
./scripts/sync_finished_books.sh --dry-run

# Skip confirmation
./scripts/sync_finished_books.sh --force

# Specific user
./scripts/sync_finished_books.sh --user-id=1
```

**Using docker exec:**
```bash
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py

# With options
docker exec -it audiobook-sync python /app/scripts/sync_finished_books.py --period=all --force

# Or enter container first
docker exec -it audiobook-sync bash
python /app/scripts/sync_finished_books.py --period=year
```

### Example output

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

### Configuration

Add to `.env` for automatic book creation:

```bash
# Enable book creation
ENABLE_BOOK_CREATE=true

# Auto-approve without manual review
BOOK_CREATE_APPROVAL_MODE=none
```

### Important notes

- Run validation first to ensure metadata quality
- Books without title/author are skipped (ERROR level)
- Books without ISBN use fuzzy matching (may create duplicates if confidence is low)
- Secondary fuzzy match at 0.6 threshold prevents most duplicates
- Rate limit: Max 20 books/day (BookWyrm API limit)
- Check TROUBLESHOOT.md if book creation fails

### Recommended workflow

```bash
# 1. Validate metadata first
./scripts/validate_abs_metadata.sh

# 2. Preview sync
./scripts/sync_finished_books.sh --dry-run

# 3. Run actual sync
./scripts/sync_finished_books.sh

# 4. Check logs if needed
docker logs audiobook-sync | tail -100
```

---

## Manual Book Mapping

For books that don't auto-match (no ISBN/ASIN or metadata issues):

### Get the IDs

**Audiobookshelf ID:**
```bash
# Check logs
docker logs audiobook-sync | grep "No mapping found"

# Output: No mapping found for book: Task Force Hammer (ID: dae3ab63-69e1-4634-84ce-64555c7129fe)
# ID is: dae3ab63-69e1-4634-84ce-64555c7129fe
```

**BookWyrm ID:**
1. Search for book on BookWyrm instance
2. Open book's page
3. URL: `https://bookwyrm.example.com/book/1894739`
4. ID: `1894739`

### Create mapping

```bash
python3 manual_map_book.py dae3ab63-69e1-4634-84ce-64555c7129fe 1894739

# Output:
# ✓ Successfully created manual mapping:
#   Audiobookshelf: Task Force Hammer
#   BookWyrm: Book ID 1894739
```

Next progress update will automatically sync to BookWyrm.

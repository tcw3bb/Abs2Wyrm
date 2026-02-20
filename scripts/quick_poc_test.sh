#!/bin/bash
set -e

echo "=========================================="
echo "Quick POC Sync Test"
echo "=========================================="
echo ""
echo "This script will:"
echo "  1. Backup current .env"
echo "  2. Create test .env pointing to POC BookWyrm"
echo "  3. Update database user credentials"
echo "  4. Restart Docker"
echo ""
read -p "Continue? (y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 1
fi

# Configuration
POC_BOOKWYRM="http://host.docker.internal:8081"
ABS_URL="https://audiobook.webbs.page"
ABS_API_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJrZXlJZCI6IjMxNTQ4ZjE1LTA1MDctNDU5MC05YzU2LTIyM2Y0NzQ3N2ZkZSIsIm5hbWUiOiJzdHVmZiIsInR5cGUiOiJhcGkiLCJpYXQiOjE3Njk5ODg5NjV9.0eMC0gOjEoPkS6yFrxqwT6iDHaef0vKXLSmgeBjTDmI"  # pragma: allowlist secret
BOOKWYRM_USER="absadmin"
BOOKWYRM_PASS="TestPass123"

# Step 1: Backup current .env
if [ -f .env ]; then
    echo "1. Backing up .env to .env.backup..."
    cp .env .env.backup
    echo "   ✓ Backup created"
else
    echo "1. No existing .env found"
fi

# Step 2: Generate encryption key
echo "2. Generating encryption key..."
ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
echo "   ✓ Key generated"

# Step 3: Create test .env (use existing database path)
echo "3. Creating test .env..."
cat > .env << EOF
# Test configuration for POC BookWyrm sync
ABS_URL=${ABS_URL}
BOOKWYRM_DOMAIN=${POC_BOOKWYRM}
ENCRYPTION_KEY=${ENCRYPTION_KEY}
DATABASE_URL=sqlite+aiosqlite:////data/sync.db

# Enable book creation
AUTO_ADD_BOOKS=true
ENABLE_BOOK_CREATE=true
BOOK_CREATE_APPROVAL_MODE=none

# Aggressive sync for testing
PAUSE_DETECTION_MINUTES=1
MIN_PROGRESS_CHANGE=1
MIN_SYNC_INTERVAL_SECONDS=10
AUTO_MATCH_THRESHOLD=0.80
MANUAL_REVIEW_THRESHOLD=0.60

# Logging
LOG_LEVEL=DEBUG
LOG_FILE=./data/logs/sync.log

# Other settings
BOOKWYRM_MAX_REQUESTS_PER_MINUTE=30
MAX_RETRY_ATTEMPTS=3
ENABLE_METRICS=true
HOST=0.0.0.0
PORT=8000
WORKERS=1
DEV_MODE=false
DRY_RUN=false
SESSION_TIMEOUT_SECONDS=86400
CONNECTION_TIMEOUT_SECONDS=30
EOF
echo "   ✓ Test .env created"

# Step 4: Update database user
echo "4. Updating database user credentials..."
ENCRYPTION_KEY="${ENCRYPTION_KEY}" BOOKWYRM_USER="${BOOKWYRM_USER}" BOOKWYRM_PASS="${BOOKWYRM_PASS}" ABS_API_KEY="${ABS_API_KEY}" python3 << 'PYTHON_SCRIPT'
import sqlite3
import sys
import os
from pathlib import Path

# Add src to path to import encryption
sys.path.insert(0, str(Path.cwd() / "src"))
from database.encryption import encrypt_password

db_path = Path("data/sync.db")
if not db_path.exists():
    print(f"   ✗ Database not found at {db_path}")
    sys.exit(1)

bookwyrm_user = os.getenv("BOOKWYRM_USER")
bookwyrm_pass = os.getenv("BOOKWYRM_PASS")
abs_api_key = os.getenv("ABS_API_KEY")

# Encrypt the credentials
encrypted_bookwyrm_pass = encrypt_password(bookwyrm_pass)
encrypted_abs_api_key = encrypt_password(abs_api_key)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Update user credentials (including re-encrypted ABS API key)
cursor.execute("""
    UPDATE users
    SET bookwyrm_username = ?,
        bookwyrm_password = ?,
        abs_api_key = ?
    WHERE username = ?
""", (bookwyrm_user, encrypted_bookwyrm_pass, encrypted_abs_api_key, "twebb"))

conn.commit()
rows_updated = cursor.rowcount
conn.close()

if rows_updated > 0:
    print(f"   ✓ Updated {rows_updated} user(s)")
else:
    print("   ⚠ No user 'twebb' found in database")
PYTHON_SCRIPT

# Step 5: Restart Docker
echo "5. Restarting Docker..."
docker-compose down
echo "   ✓ Container stopped"
docker-compose up -d
echo "   ✓ Container started"

# Step 6: Wait for startup
echo "6. Waiting for service startup..."
sleep 5
echo "   ✓ Ready"

echo ""
echo "=========================================="
echo "POC Test Active"
echo "=========================================="
echo ""
echo "Configuration:"
echo "  - BookWyrm: http://${POC_BOOKWYRM}"
echo "  - ABS: ${ABS_URL}"
echo "  - Database: data/sync.db"
echo ""
echo "Monitor logs:"
echo "  docker-compose logs -f sync-service"
echo ""
echo "Check BookWyrm:"
echo "  http://localhost:8081"
echo ""
echo "Restore original:"
echo "  ./restore_from_test.sh"
echo ""

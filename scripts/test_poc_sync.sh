#!/bin/bash
set -e

echo "=========================================="
echo "Abs2Wyrm POC Sync Test with Docker"
echo "=========================================="
echo ""

# Configuration
POC_BOOKWYRM="http://host.docker.internal:8081"
ABS_URL="https://audiobook.webbs.page"
ABS_API_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJrZXlJZCI6IjMxNTQ4ZjE1LTA1MDctNDU5MC05YzU2LTIyM2Y0NzQ3N2ZkZSIsIm5hbWUiOiJzdHVmZiIsInR5cGUiOiJhcGkiLCJpYXQiOjE3Njk5ODg5NjV9.0eMC0gOjEoPkS6yFrxqwT6iDHaef0vKXLSmgeBjTDmI"  # pragma: allowlist secret
BOOKWYRM_USER="absadmin"
BOOKWYRM_PASS="TestPass123"

# Backup current environment
if [ -f .env ]; then
    echo "1. Backing up current .env to .env.backup..."
    cp .env .env.backup
fi

# Don't create a new database - just update configuration

# Backup current database (optional - not needed for test)
# if [ -f data/sync.db ]; then
#     echo "2. Backing up current database to data/sync.db.backup..."
#     cp data/sync.db data/sync.db.backup
# fi

echo "2. Using existing database (data/sync.db)..."

# Generate a test encryption key
ENCRYPTION_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# Create test .env
echo "4. Creating test .env configuration..."
cat > .env.test << EOF
# Test configuration for POC BookWyrm sync
ABS_URL=${ABS_URL}
BOOKWYRM_DOMAIN=${POC_BOOKWYRM}
ENCRYPTION_KEY=${ENCRYPTION_KEY}
DATABASE_URL=sqlite+aiosqlite:////data/sync_test.db

# Enable book creation for testing
AUTO_ADD_BOOKS=true
ENABLE_BOOK_CREATE=true
BOOK_CREATE_APPROVAL_MODE=none

# Sync settings - more aggressive for testing
PAUSE_DETECTION_MINUTES=1
MIN_PROGRESS_CHANGE=1
MIN_SYNC_INTERVAL_SECONDS=10
AUTO_MATCH_THRESHOLD=0.80
MANUAL_REVIEW_THRESHOLD=0.60

# Logging
LOG_LEVEL=DEBUG
LOG_FILE=/data/logs/sync_test.log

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

# Copy test env to main .env
cp .env.test .env

echo "5. Initializing test database and creating user..."
# Set environment variables for Python script
export ABS_API_KEY="${ABS_API_KEY}"
export BOOKWYRM_USER="${BOOKWYRM_USER}"
export BOOKWYRM_PASS="${BOOKWYRM_PASS}"

# Run Python script in venv
source venv/bin/activate
python3 setup_test_user.py
deactivate

echo ""
echo "6. Stopping current Docker container..."
docker-compose down

echo ""
echo "7. Starting Docker container with test configuration..."
docker-compose up -d

echo ""
echo "8. Waiting for service to start..."
sleep 5

echo ""
echo "=========================================="
echo "POC Sync Test Started"
echo "=========================================="
echo ""
echo "Configuration:"
echo "  - BookWyrm: ${POC_BOOKWYRM}"
echo "  - ABS: ${ABS_URL}"
echo "  - User: twebb (absadmin@BookWyrm)"
echo "  - Database: data/sync_test.db"
echo "  - Logs: data/logs/sync_test.log"
echo ""
echo "Docker container is now running and should:"
echo "  1. Connect to ABS via API key"
echo "  2. Poll for books with progress"
echo "  3. Match books with BookWyrm"
echo "  4. Create missing books automatically"
echo "  5. Sync progress to BookWyrm"
echo ""
echo "Monitor logs with:"
echo "  docker-compose logs -f sync-service"
echo ""
echo "Check BookWyrm at:"
echo "  http://localhost:8081"
echo ""
echo "Restore original config with:"
echo "  ./restore_from_test.sh"
echo ""

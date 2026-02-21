#!/bin/bash
#
# Wrapper script to run manual sync of finished books inside Docker container.
#
# Usage:
#   ./scripts/sync_finished_books.sh [options]
#
# Examples:
#   # Sync books finished in last year (default)
#   ./scripts/sync_finished_books.sh
#
#   # Sync books finished in last month
#   ./scripts/sync_finished_books.sh --period=month
#
#   # Sync ALL finished books ever
#   ./scripts/sync_finished_books.sh --period=all
#
#   # Preview what would happen (no changes)
#   ./scripts/sync_finished_books.sh --dry-run
#
#   # Skip confirmation prompt
#   ./scripts/sync_finished_books.sh --force
#
# Options:
#   --user-id=ID     User ID to sync (default: first user)
#   --period=PERIOD  Time period: year (default), month, all
#   --dry-run        Preview only, make no changes
#   --force          Skip confirmation prompt
#   --help, -h       Show this help message

set -e

CONTAINER_NAME="${CONTAINER_NAME:-audiobook-sync}"
SCRIPT_PATH="/app/scripts/sync_finished_books.py"

# Check if docker container is running
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "❌ Docker container '${CONTAINER_NAME}' is not running"
    echo ""
    echo "Start it with:"
    echo "  cd /home/twebb/code/Abs2Wyrm"
    echo "  docker-compose up -d"
    exit 1
fi

# Show help if requested
if [[ "$*" =~ (--help|-h) ]]; then
    docker exec "${CONTAINER_NAME}" python "${SCRIPT_PATH}" --help
    exit 0
fi

# Run the script inside the container
# Use -i only if stdin is a terminal (allows both interactive and non-interactive usage)
if [ -t 0 ]; then
    docker exec -it "${CONTAINER_NAME}" python "${SCRIPT_PATH}" "$@"
else
    docker exec "${CONTAINER_NAME}" python "${SCRIPT_PATH}" "$@"
fi

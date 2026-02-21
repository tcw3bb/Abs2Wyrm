#!/bin/bash
#
# Wrapper script to run ABS metadata validation inside Docker container.
#
# Usage:
#   ./scripts/validate_abs_metadata.sh [options]
#
# Examples:
#   # Validate and auto-fix issues (default)
#   ./scripts/validate_abs_metadata.sh
#
#   # Validate only, no auto-fix
#   ./scripts/validate_abs_metadata.sh --no-auto-fix
#
#   # Show all issues including INFO level
#   ./scripts/validate_abs_metadata.sh --show-all
#
# Options:
#   --user-id=ID     User ID to validate (default: first user)
#   --no-auto-fix    Disable automatic fixing of issues
#   --show-all       Show all issues including INFO level
#   --help, -h       Show this help message

set -e

CONTAINER_NAME="${CONTAINER_NAME:-audiobook-sync}"
SCRIPT_PATH="/app/scripts/validate_abs_metadata.py"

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
docker exec -it "${CONTAINER_NAME}" python "${SCRIPT_PATH}" "$@"

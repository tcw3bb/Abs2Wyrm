#!/bin/bash
# Update Docker base image digests
# Run this script periodically to update to latest secure base images

set -e

echo "Fetching latest python:3.11-slim digest..."

# Pull latest image
docker pull python:3.11-slim

# Get digest
DIGEST=$(docker inspect python:3.11-slim --format='{{index .RepoDigests 0}}' | cut -d'@' -f2)

if [ -z "$DIGEST" ]; then
    echo "ERROR: Failed to extract digest"
    exit 1
fi

echo "Latest digest: $DIGEST"

# Update Dockerfile
if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    sed -i '' "s|python:3.11-slim@sha256:[a-f0-9]*|python:3.11-slim@$DIGEST|g" Dockerfile
else
    # Linux
    sed -i "s|python:3.11-slim@sha256:[a-f0-9]*|python:3.11-slim@$DIGEST|g" Dockerfile
fi

# Update date comment
CURRENT_DATE=$(date +%Y-%m-%d)
if [[ "$OSTYPE" == "darwin"* ]]; then
    sed -i '' "s|# Digests updated: .*|# Digests updated: $CURRENT_DATE|" Dockerfile
else
    sed -i "s|# Digests updated: .*|# Digests updated: $CURRENT_DATE|" Dockerfile
fi

echo "✓ Dockerfile updated with new digest"
echo ""
echo "IMPORTANT: Test the build before committing:"
echo "  docker build -t audiobook-sync:test ."
echo "  docker run --rm audiobook-sync:test python --version"
echo ""
echo "If tests pass, commit the changes:"
echo "  git add Dockerfile"
echo "  git commit -m 'chore: update base image digest for python:3.11-slim'"

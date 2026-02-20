#!/bin/bash
set -e

echo "=========================================="
echo "Restoring Original Configuration"
echo "=========================================="
echo ""

# Check if backup exists
if [ ! -f .env.backup ]; then
    echo "Error: No .env.backup found!"
    echo "Cannot restore original configuration."
    exit 1
fi

# Step 1: Restore .env
echo "1. Restoring .env from backup..."
cp .env.backup .env
echo "   ✓ .env restored"

# Step 2: Restart Docker
echo "2. Restarting Docker with original config..."
docker-compose down
echo "   ✓ Container stopped"
docker-compose up -d
echo "   ✓ Container started"

# Step 3: Wait for startup
echo "3. Waiting for service startup..."
sleep 5
echo "   ✓ Ready"

echo ""
echo "=========================================="
echo "Original Configuration Restored"
echo "=========================================="
echo ""
echo "The service is now running with original settings."
echo ""
echo "Monitor logs:"
echo "  docker-compose logs -f sync-service"
echo ""

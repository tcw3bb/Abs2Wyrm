#!/bin/bash
# Verify Docker image signatures with Cosign

set -e

IMAGE_NAME=${1:-audiobook-storygraph:latest}

# Check if cosign is installed
if ! command -v cosign &> /dev/null; then
    echo "ERROR: cosign is not installed"
    echo "Install from: https://docs.sigstore.dev/cosign/installation/"
    exit 1
fi

if [ ! -f cosign.pub ]; then
    echo "ERROR: cosign.pub not found"
    echo "Public key is required to verify image signatures"
    exit 1
fi

echo "Verifying image: $IMAGE_NAME"
echo ""

cosign verify --key cosign.pub $IMAGE_NAME

echo ""
echo "✅ Image signature verified successfully!"

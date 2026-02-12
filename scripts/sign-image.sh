#!/bin/bash
# Sign Docker images with Cosign

set -e

IMAGE_NAME=${1:-audiobook-storygraph:latest}

echo "Signing image: $IMAGE_NAME"

# Check if cosign is installed
if ! command -v cosign &> /dev/null; then
    echo "ERROR: cosign is not installed"
    echo "Install from: https://docs.sigstore.dev/cosign/installation/"
    exit 1
fi

# Generate key pair if doesn't exist
if [ ! -f cosign.key ]; then
    echo "Generating Cosign key pair..."
    cosign generate-key-pair
    echo ""
    echo "IMPORTANT: Store cosign.key securely and add to .gitignore!"
    echo "The private key (cosign.key) should NEVER be committed to git."
    echo ""
fi

# Sign the image
echo "Signing the image..."
cosign sign --key cosign.key $IMAGE_NAME

echo ""
echo "Image signed successfully!"
echo "Verify with: cosign verify --key cosign.pub $IMAGE_NAME"

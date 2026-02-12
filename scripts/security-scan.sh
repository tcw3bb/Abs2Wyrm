#!/bin/bash
# Local security scanning with Trivy

set -e

echo "Building Docker image..."
docker build -t audiobook-storygraph:local .

echo ""
echo "Running Trivy vulnerability scanner..."
echo "Scanning for CRITICAL and HIGH severity vulnerabilities"
echo ""

trivy image \
  --severity CRITICAL,HIGH \
  --format table \
  --exit-code 1 \
  audiobook-storygraph:local

echo ""
echo "Security scan completed successfully!"

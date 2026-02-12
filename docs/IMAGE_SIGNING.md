# Docker Image Signing Guide

This guide covers how to sign and verify Docker images using Cosign to ensure image integrity and authenticity.

## Overview

Image signing provides cryptographic proof that:
- The image came from a trusted source
- The image has not been tampered with since signing
- The image matches what the publisher intended to distribute

## Prerequisites

Install Cosign from [https://docs.sigstore.dev/cosign/installation/](https://docs.sigstore.dev/cosign/installation/)

**Linux/macOS (Homebrew):**
```bash
brew install cosign
```

**Linux (Binary):**
```bash
curl -LO https://github.com/sigstore/cosign/releases/latest/download/cosign-linux-amd64
sudo mv cosign-linux-amd64 /usr/local/bin/cosign
sudo chmod +x /usr/local/bin/cosign
```

**Verify installation:**
```bash
cosign version
```

## Generating Signing Keys

Generate a key pair (only needed once):

```bash
cd /path/to/audiobook-storygraph
cosign generate-key-pair
```

This creates:
- `cosign.key` - Private key (NEVER commit to git, keep secure)
- `cosign.pub` - Public key (safe to commit, used for verification)

**IMPORTANT SECURITY NOTES:**
- The private key (`cosign.key`) should be stored securely
- Add `cosign.key` to `.gitignore` (already done)
- Only commit the public key (`cosign.pub`)
- Protect the private key with a strong passphrase when prompted
- Back up the private key to a secure location (password manager, vault)

## Signing Images

### Manual Signing

Sign a locally built image:

```bash
./scripts/sign-image.sh audiobook-storygraph:latest
```

Or manually:

```bash
docker build -t audiobook-storygraph:latest .
cosign sign --key cosign.key audiobook-storygraph:latest
```

### Signing Different Image Tags

```bash
./scripts/sign-image.sh audiobook-storygraph:v1.0.0
./scripts/sign-image.sh audiobook-storygraph:production
```

## Verifying Images

### Manual Verification

Verify an image signature:

```bash
./scripts/verify-image.sh audiobook-storygraph:latest
```

Or manually:

```bash
cosign verify --key cosign.pub audiobook-storygraph:latest
```

**Successful verification output:**
```
Verification for audiobook-storygraph:latest --
The following checks were performed on each of these signatures:
  - The cosign claims were validated
  - The signatures were verified against the specified public key
```

### Verification in docker-compose

Add verification before deployment:

```bash
# Verify before starting services
./scripts/verify-image.sh audiobook-storygraph:latest && docker-compose up -d
```

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Build and Sign Image

on:
  push:
    tags:
      - 'v*'

jobs:
  build-sign:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Build image
        run: docker build -t audiobook-storygraph:${{ github.ref_name }} .

      - name: Install Cosign
        uses: sigstore/cosign-installer@v3

      - name: Sign image
        env:
          COSIGN_KEY: ${{ secrets.COSIGN_PRIVATE_KEY }}
          COSIGN_PASSWORD: ${{ secrets.COSIGN_PASSWORD }}
        run: |
          echo "$COSIGN_KEY" > cosign.key
          cosign sign --key cosign.key audiobook-storygraph:${{ github.ref_name }}
          rm cosign.key
```

**Required GitHub Secrets:**
- `COSIGN_PRIVATE_KEY` - Contents of `cosign.key`
- `COSIGN_PASSWORD` - Passphrase for the private key

### Gitea Actions Example

```yaml
name: Build and Sign Image

on:
  push:
    tags:
      - 'v*'

jobs:
  build-sign:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Build image
        run: docker build -t git.example.com/user/audiobook-storygraph:${{ gitea.ref_name }} .

      - name: Sign image
        env:
          COSIGN_KEY: ${{ secrets.COSIGN_PRIVATE_KEY }}
          COSIGN_PASSWORD: ${{ secrets.COSIGN_PASSWORD }}
        run: |
          echo "$COSIGN_KEY" > cosign.key
          cosign sign --key cosign.key git.example.com/user/audiobook-storygraph:${{ gitea.ref_name }}
          rm cosign.key
```

## Verifying Images in Production

### Docker Compose with Verification

Add a pre-deployment check:

```bash
#!/bin/bash
# deploy.sh

set -e

IMAGE="audiobook-storygraph:latest"

echo "Verifying image signature..."
if ./scripts/verify-image.sh "$IMAGE"; then
    echo "Signature verified, deploying..."
    docker-compose up -d
else
    echo "ERROR: Image verification failed!"
    exit 1
fi
```

### Kubernetes Admission Controller

Use a policy engine like [Kyverno](https://kyverno.io/) or [OPA Gatekeeper](https://open-policy-agent.github.io/gatekeeper/) to enforce signature verification:

```yaml
apiVersion: kyverno.io/v1
kind: ClusterPolicy
metadata:
  name: check-image-signatures
spec:
  validationFailureAction: enforce
  rules:
  - name: verify-cosign-signature
    match:
      resources:
        kinds:
        - Pod
    verifyImages:
    - imageReferences:
      - "audiobook-storygraph:*"
      attestors:
      - entries:
        - keys:
            publicKeys: |-
              -----BEGIN PUBLIC KEY-----
              [Your cosign.pub contents]
              -----END PUBLIC KEY-----
```

## Key Management Best Practices

### Development Environment

1. Generate keys locally
2. Store private key in password manager
3. Back up to secure location
4. Never commit `cosign.key` to git

### Production Environment

1. Use hardware security module (HSM) or cloud KMS:
   ```bash
   # AWS KMS example
   cosign sign --key awskms:///alias/cosign-key audiobook-storygraph:latest

   # Google Cloud KMS example
   cosign sign --key gcpkms://projects/PROJECT_ID/locations/LOCATION/keyRings/RING/cryptoKeys/KEY audiobook-storygraph:latest
   ```

2. Use keyless signing (experimental):
   ```bash
   cosign sign audiobook-storygraph:latest
   ```

### Key Rotation

Rotate keys periodically (recommended: yearly):

1. Generate new key pair
2. Sign new images with new key
3. Keep old public key for verifying older images
4. Update CI/CD with new private key
5. Communicate key rotation to users

## Troubleshooting

### Error: "cosign: command not found"

Install Cosign following the prerequisites section.

### Error: "signature verification failed"

Possible causes:
- Image was modified after signing
- Wrong public key used for verification
- Image was not signed
- Signature expired (if using keyless signing)

Solution: Re-sign the image with the correct private key.

### Error: "private key requires a password"

If you didn't set a password during key generation:
```bash
rm cosign.key cosign.pub
cosign generate-key-pair  # Set password when prompted
```

## Additional Resources

- [Cosign Documentation](https://docs.sigstore.dev/cosign/overview/)
- [Sigstore Project](https://www.sigstore.dev/)
- [Container Image Signing Best Practices](https://cloud.google.com/architecture/binary-authorization-overview)
- [Supply Chain Security with Cosign](https://docs.sigstore.dev/cosign/signing/signing_with_containers/)

## Summary

- **Always** verify images before deployment
- **Never** commit private keys to version control
- **Rotate** keys periodically
- **Automate** signing in CI/CD pipelines
- **Document** key management procedures for your team

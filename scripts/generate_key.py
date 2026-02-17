#!/usr/bin/env python3
"""
Generate Fernet encryption keys for secure data storage.

This script generates cryptographically secure Fernet keys suitable for
encrypting sensitive data like passwords and session tokens.

Usage:
    # Generate key and print to stdout
    python scripts/generate_key.py

    # Generate key and save to file with secure permissions
    python scripts/generate_key.py --output /path/to/keyfile

    # Generate key for environment variable
    python scripts/generate_key.py --env

Examples:
    # For .env file
    python scripts/generate_key.py --env >> .env

    # For secure file storage
    python scripts/generate_key.py --output /etc/secrets/encryption.key

Security Notes:
    - Keys are 32 bytes (256 bits) encoded as base64
    - Output files are created with mode 0o600 (read/write for owner only)
    - Keys should be stored securely and never committed to version control
    - Each environment should have a unique key
"""

import argparse
import os
import sys
from pathlib import Path

from cryptography.fernet import Fernet


def generate_key() -> bytes:
    """
    Generate a new Fernet encryption key.

    Returns:
        32-byte Fernet key encoded as base64.
    """
    return Fernet.generate_key()


def save_key_to_file(key: bytes, output_path: str) -> None:
    """
    Save encryption key to file with secure permissions.

    Creates parent directories if needed and sets file permissions to 0o600
    (read/write for owner only).

    Args:
        key: Fernet key bytes to save.
        output_path: Path to output file.

    Raises:
        OSError: If file cannot be created or permissions cannot be set.
    """
    path = Path(output_path)

    # Create parent directories if needed
    path.parent.mkdir(parents=True, exist_ok=True)

    # Write key to file
    path.write_bytes(key)

    # Set secure permissions (owner read/write only)
    os.chmod(path, 0o600)

    print(f"Key saved to {output_path} with permissions 0o600", file=sys.stderr)


def print_key_for_env(key: bytes) -> None:
    """
    Print key in format suitable for .env file.

    Args:
        key: Fernet key bytes to print.
    """
    key_str = key.decode("utf-8")
    print(f"ENCRYPTION_KEY={key_str}")


def print_key_raw(key: bytes) -> None:
    """
    Print key as raw base64 string.

    Args:
        key: Fernet key bytes to print.
    """
    print(key.decode("utf-8"))


def main() -> None:
    """Main entry point for key generation script."""
    parser = argparse.ArgumentParser(
        description="Generate Fernet encryption keys for secure data storage.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Print key for manual copying
  %(prog)s

  # Generate key for .env file
  %(prog)s --env

  # Save key to secure file
  %(prog)s --output /etc/secrets/encryption.key

  # Append to .env file
  %(prog)s --env >> .env

Security Notes:
  - Keys are 32 bytes (256 bits) encoded as base64
  - Never commit keys to version control
  - Each environment should have a unique key
  - Store keys securely with restricted permissions
        """,
    )

    parser.add_argument(
        "--output",
        "-o",
        type=str,
        metavar="FILE",
        help="Save key to file with chmod 600 permissions",
    )

    parser.add_argument(
        "--env",
        action="store_true",
        help="Output in .env file format (ENCRYPTION_KEY=...)",
    )

    args = parser.parse_args()

    # Generate key
    key = generate_key()

    # Output based on arguments
    if args.output:
        # Save to file with secure permissions
        try:
            save_key_to_file(key, args.output)
            print(f"\nGenerated key: {key.decode('utf-8')}", file=sys.stderr)
        except OSError as e:
            print(f"Error saving key to file: {e}", file=sys.stderr)
            sys.exit(1)
    elif args.env:
        # Print in .env format
        print_key_for_env(key)
    else:
        # Print raw key
        print("\nGenerated Fernet encryption key:", file=sys.stderr)
        print_key_raw(key)
        print("\nUsage:", file=sys.stderr)
        print("  - Add to .env: ENCRYPTION_KEY=<key>", file=sys.stderr)
        print("  - Set in environment: export ENCRYPTION_KEY=<key>", file=sys.stderr)
        print(
            "  - Save to file: python scripts/generate_key.py --output /path/to/keyfile",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()

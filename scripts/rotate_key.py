#!/usr/bin/env python3
"""
Rotate encryption keys and re-encrypt existing data.

This script manages encryption key rotation by:
1. Decrypting all data with the old key(s)
2. Re-encrypting with the new key
3. Updating the database

Key rotation is essential for maintaining security hygiene and recovering
from potential key compromise.

IMPORTANT: This is a stub implementation. Full implementation requires:
- Database connection and session management
- Transaction handling for atomic updates
- Backup and rollback capabilities
- Verification of successful re-encryption

Usage:
    # Rotate to a new key (interactive)
    python scripts/rotate_key.py

    # Rotate with explicit keys
    python scripts/rotate_key.py --old-key <old-key> --new-key <new-key>

    # Rotate using key files
    python scripts/rotate_key.py --old-key-file /old/key --new-key-file /new/key

    # Dry run to test without making changes
    python scripts/rotate_key.py --dry-run

Security Notes:
    - Always backup your database before rotation
    - Test with --dry-run first
    - Verify all data decrypts successfully before deleting old key
    - Keep old key available for rollback until verified
    - Update ENCRYPTION_KEY in .env after successful rotation
"""

import argparse
import sys
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken


def load_key_from_file(key_path: str) -> bytes:
    """
    Load encryption key from file.

    Args:
        key_path: Path to key file.

    Returns:
        Key bytes.

    Raises:
        FileNotFoundError: If key file doesn't exist.
        ValueError: If key file is empty or invalid.
    """
    path = Path(key_path)
    if not path.exists():
        raise FileNotFoundError(f"Key file not found: {key_path}")

    key_bytes = path.read_bytes().strip()
    if not key_bytes:
        raise ValueError(f"Key file is empty: {key_path}")

    # Validate key format
    try:
        Fernet(key_bytes)
    except Exception as e:
        raise ValueError(f"Invalid key format in {key_path}: {e}") from e

    return key_bytes


def validate_key(key: str) -> bytes:
    """
    Validate that a key string is a valid Fernet key.

    Args:
        key: Key string to validate.

    Returns:
        Key as bytes.

    Raises:
        ValueError: If key is invalid.
    """
    try:
        key_bytes = key.encode('utf-8')
        Fernet(key_bytes)
        return key_bytes
    except Exception as e:
        raise ValueError(f"Invalid Fernet key: {e}") from e


def test_decryption(encrypted_data: bytes, key: bytes) -> bool:
    """
    Test if data can be decrypted with given key.

    Args:
        encrypted_data: Data to decrypt.
        key: Encryption key.

    Returns:
        True if decryption succeeds, False otherwise.
    """
    try:
        fernet = Fernet(key)
        fernet.decrypt(encrypted_data)
        return True
    except InvalidToken:
        return False
    except Exception:
        return False


def re_encrypt_data(encrypted_data: bytes, old_key: bytes, new_key: bytes) -> bytes:
    """
    Decrypt data with old key and re-encrypt with new key.

    Args:
        encrypted_data: Data encrypted with old key.
        old_key: Old encryption key.
        new_key: New encryption key.

    Returns:
        Data re-encrypted with new key.

    Raises:
        ValueError: If decryption or re-encryption fails.
    """
    try:
        # Decrypt with old key
        old_fernet = Fernet(old_key)
        plaintext = old_fernet.decrypt(encrypted_data)

        # Re-encrypt with new key
        new_fernet = Fernet(new_key)
        new_encrypted = new_fernet.encrypt(plaintext)

        return new_encrypted
    except InvalidToken as e:
        raise ValueError("Failed to decrypt with old key - key mismatch?") from e
    except Exception as e:
        raise ValueError(f"Re-encryption failed: {e}") from e


def perform_rotation(
    old_key: bytes, new_key: bytes, dry_run: bool = False
) -> None:
    """
    Perform key rotation on all encrypted data in database.

    STUB IMPLEMENTATION: This is a placeholder showing the rotation flow.
    Full implementation requires database integration.

    Args:
        old_key: Current encryption key.
        new_key: New encryption key to rotate to.
        dry_run: If True, simulate rotation without making changes.

    Raises:
        NotImplementedError: This is a stub implementation.
    """
    print("=" * 70)
    print("ENCRYPTION KEY ROTATION")
    print("=" * 70)
    print()

    if dry_run:
        print("DRY RUN MODE - No changes will be made")
        print()

    # TODO: Implement full rotation process
    # Steps required:
    # 1. Connect to database
    # 2. Begin transaction
    # 3. Load all encrypted data (passwords, sessions)
    # 4. Re-encrypt each item
    # 5. Update database
    # 6. Commit transaction
    # 7. Verify all data can be decrypted with new key

    print("Key rotation process:")
    print("  1. Validate old and new keys")
    print("  2. Connect to database")
    print("  3. Begin transaction")
    print("  4. Re-encrypt user passwords")
    print("  5. Re-encrypt session cookies")
    print("  6. Update database")
    print("  7. Verify data integrity")
    print("  8. Commit changes")
    print()

    print("STUB IMPLEMENTATION - Full rotation not yet implemented")
    print()
    print("To implement key rotation:")
    print("  1. Add database session management")
    print("  2. Query all User records")
    print("  3. Decrypt and re-encrypt bookwyrm_password_encrypted")
    print("  4. Decrypt and re-encrypt bookwyrm_session_encrypted")
    print("  5. Update records in transaction")
    print("  6. Add verification and rollback on failure")
    print()
    print("For now, manual rotation process:")
    print("  1. Backup database: cp /data/sync.db /data/sync.db.backup")
    print("  2. Generate new key: python scripts/generate_key.py")
    print("  3. Update LEGACY_ENCRYPTION_KEYS in .env with old key")
    print("  4. Update ENCRYPTION_KEY in .env with new key")
    print("  5. Restart service - will decrypt with rotation support")
    print("  6. Force user re-authentication to re-encrypt with new key")
    print()

    raise NotImplementedError(
        "Full key rotation not yet implemented. "
        "See script documentation for manual rotation process."
    )


def main() -> None:
    """Main entry point for key rotation script."""
    parser = argparse.ArgumentParser(
        description="Rotate encryption keys and re-encrypt existing data.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Interactive rotation
  %(prog)s

  # Rotate with explicit keys
  %(prog)s --old-key <old-key> --new-key <new-key>

  # Rotate using key files
  %(prog)s --old-key-file /old/key --new-key-file /new/key

  # Test rotation without changes
  %(prog)s --dry-run --old-key <old-key> --new-key <new-key>

Manual Rotation Process (until script is fully implemented):
  1. Backup database
  2. Generate new key
  3. Add old key to LEGACY_ENCRYPTION_KEYS
  4. Update ENCRYPTION_KEY with new key
  5. Restart service
  6. Force user re-authentication

See docs/KEY_MANAGEMENT.md for detailed instructions.
        """,
    )

    parser.add_argument(
        "--old-key",
        type=str,
        metavar="KEY",
        help="Current encryption key (base64)",
    )

    parser.add_argument(
        "--new-key",
        type=str,
        metavar="KEY",
        help="New encryption key (base64)",
    )

    parser.add_argument(
        "--old-key-file",
        type=str,
        metavar="FILE",
        help="File containing current encryption key",
    )

    parser.add_argument(
        "--new-key-file",
        type=str,
        metavar="FILE",
        help="File containing new encryption key",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate rotation without making changes",
    )

    args = parser.parse_args()

    # Load old key
    old_key: Optional[bytes] = None
    if args.old_key:
        old_key = validate_key(args.old_key)
    elif args.old_key_file:
        old_key = load_key_from_file(args.old_key_file)
    else:
        print("Error: Must specify --old-key or --old-key-file", file=sys.stderr)
        sys.exit(1)

    # Load new key
    new_key: Optional[bytes] = None
    if args.new_key:
        new_key = validate_key(args.new_key)
    elif args.new_key_file:
        new_key = load_key_from_file(args.new_key_file)
    else:
        print("Error: Must specify --new-key or --new-key-file", file=sys.stderr)
        sys.exit(1)

    # Validate keys are different
    if old_key == new_key:
        print("Error: Old and new keys are identical", file=sys.stderr)
        sys.exit(1)

    try:
        perform_rotation(old_key, new_key, dry_run=args.dry_run)
    except NotImplementedError as e:
        print(f"\n{e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error during key rotation: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

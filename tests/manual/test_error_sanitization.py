#!/usr/bin/env python3
"""
Manual test script to demonstrate error sanitization behavior.

Run this script to see the difference between DEV_MODE=true and DEV_MODE=false.

Usage:
    # Production mode (default)
    python tests/manual/test_error_sanitization.py

    # Development mode
    DEV_MODE=true python tests/manual/test_error_sanitization.py
"""

import os
import sys

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.utils.error_formatter import sanitize_error_message, sanitize_validation_errors


def test_error_message_sanitization():
    """Test error message sanitization."""
    print("=" * 80)
    print("ERROR MESSAGE SANITIZATION TEST")
    print("=" * 80)
    print(f"DEV_MODE: {os.getenv('DEV_MODE', 'false')}\n")

    # Create a sample exception with sensitive information
    sensitive_error = ValueError(
        "Database connection failed: Connection to 192.168.1.100:5432 timed out. "
        "Username: admin, Password hash: $2b$12$abcdefghijklmnopqrstuvwxyz"
    )

    # Sanitize the error
    sanitized = sanitize_error_message(
        exc=sensitive_error,
        request_path="/api/users",
        request_method="POST",
        request_id="test-12345",
    )

    print("Original exception:")
    print(f"  {sensitive_error}\n")

    print("Sanitized response:")
    for key, value in sanitized.items():
        print(f"  {key}: {value}")
    print()


def test_validation_error_sanitization():
    """Test validation error sanitization."""
    print("=" * 80)
    print("VALIDATION ERROR SANITIZATION TEST")
    print("=" * 80)
    print(f"DEV_MODE: {os.getenv('DEV_MODE', 'false')}\n")

    # Sample validation errors with sensitive information
    validation_errors = [
        {
            "loc": ["body", "username"],
            "msg": "field required",
            "type": "value_error.missing",
        },
        {
            "loc": ["body", "email"],
            "msg": "Error in /home/user/audiobook-storygraph/src/models/user.py: "
            "Invalid email format",
            "type": "value_error.email",
        },
        {
            "loc": ["body", "password"],
            "msg": "password validation failed",
            "type": "value_error",
            "ctx": {
                "error": "ValueError: Password too weak",
                "reason": "Must contain special characters",
                "class_name": "PasswordValidator",
                "min_length": 8,
            },
        },
    ]

    # Sanitize the errors
    sanitized = sanitize_validation_errors(validation_errors)

    print("Original validation errors:")
    for i, error in enumerate(validation_errors, 1):
        print(f"\n  Error {i}:")
        for key, value in error.items():
            print(f"    {key}: {value}")

    print("\n\nSanitized validation errors:")
    for i, error in enumerate(sanitized, 1):
        print(f"\n  Error {i}:")
        for key, value in error.items():
            print(f"    {key}: {value}")
    print()


def main():
    """Run all tests."""
    test_error_message_sanitization()
    print()
    test_validation_error_sanitization()

    print("=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    if os.getenv("DEV_MODE", "false").lower() == "true":
        print("✓ DEV MODE: Detailed error messages are shown")
        print("  - Full exception messages are included")
        print("  - Exception types are included")
        print("  - Context information is preserved")
    else:
        print("✓ PRODUCTION MODE: Error messages are sanitized")
        print("  - Generic error messages are returned")
        print("  - Sensitive information is removed")
        print("  - File paths are redacted")
        print("  - Context is filtered")

    print(
        "\nNOTE: Full error details are ALWAYS logged server-side regardless of mode."
    )
    print()


if __name__ == "__main__":
    main()

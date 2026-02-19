"""
Command-line tool for managing API keys.

Usage:
    python -m src.auth.manage_keys create <user_id> <name> <scopes> [--days <days>]
    python -m src.auth.manage_keys list <user_id>
    python -m src.auth.manage_keys revoke <api_key_id>
    python -m src.auth.manage_keys cleanup
    python -m src.auth.manage_keys rotate <api_key_id> [--days <days>]

Examples:
    # Create a key with multiple scopes
    python -m src.auth.manage_keys create 1 "Production API" "books:read,books:write" --days 365

    # List all keys for user
    python -m src.auth.manage_keys list 1

    # Revoke a key
    python -m src.auth.manage_keys revoke 5

    # Cleanup expired keys
    python -m src.auth.manage_keys cleanup

    # Rotate a key (create new, deactivate old)
    python -m src.auth.manage_keys rotate 5 --days 365
"""

import argparse
import asyncio
import logging
import sys

from src.auth.utils import (
    cleanup_expired_keys,
    create_api_key,
    list_user_api_keys,
    revoke_api_key,
    rotate_api_key,
)
from src.database.session import get_db_context

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


async def cmd_create(args: argparse.Namespace) -> None:
    """Create a new API key."""
    scopes = [s.strip() for s in args.scopes.split(",")] if args.scopes else []

    async with get_db_context() as session:
        raw_key = await create_api_key(
            session=session,
            user_id=args.user_id,
            name=args.name,
            scopes=scopes,
            days_valid=args.days,
        )

        print("\n" + "=" * 80)
        print("API KEY CREATED SUCCESSFULLY")
        print("=" * 80)
        print(f"\nAPI Key: {raw_key}")
        print(f"User ID: {args.user_id}")
        print(f"Name: {args.name}")
        print(f"Scopes: {', '.join(scopes) if scopes else 'None'}")
        print(f"Valid for: {args.days} days" if args.days else "Valid forever")
        print("\nWARNING: Save this key now! It cannot be retrieved later.")
        print("=" * 80 + "\n")


async def cmd_list(args: argparse.Namespace) -> None:
    """List all API keys for a user."""
    async with get_db_context() as session:
        keys = await list_user_api_keys(session, args.user_id)

        if not keys:
            print(f"No API keys found for user {args.user_id}")
            return

        print(f"\nAPI Keys for User {args.user_id}:")
        print("=" * 100)
        print(
            f"{'ID':<6} {'Name':<25} {'Active':<8} {'Scopes':<30} {'Created':<20} {'Expires':<20}"
        )
        print("=" * 100)

        for key in keys:
            active_str = "Yes" if key.is_active else "No"
            scopes_str = ", ".join(key.scopes[:3]) if key.scopes else "None"
            if key.scopes and len(key.scopes) > 3:
                scopes_str += "..."

            created_str = key.created_at.strftime("%Y-%m-%d %H:%M")
            expires_str = (
                key.expires_at.strftime("%Y-%m-%d %H:%M") if key.expires_at else "Never"
            )

            # Check if expired
            if key.is_expired():
                expires_str += " (EXPIRED)"

            print(
                f"{key.id:<6} {key.name[:24]:<25} {active_str:<8} "
                f"{scopes_str:<30} {created_str:<20} {expires_str:<20}"
            )

        print("=" * 100 + "\n")


async def cmd_revoke(args: argparse.Namespace) -> None:
    """Revoke an API key."""
    async with get_db_context() as session:
        success = await revoke_api_key(session, args.api_key_id)

        if success:
            print(f"API key {args.api_key_id} has been revoked successfully.")
        else:
            print(f"API key {args.api_key_id} not found.")
            sys.exit(1)


async def cmd_cleanup(args: argparse.Namespace) -> None:
    """Cleanup expired API keys."""
    async with get_db_context() as session:
        count = await cleanup_expired_keys(session)
        print(f"Deactivated {count} expired API keys.")


async def cmd_rotate(args: argparse.Namespace) -> None:
    """Rotate an API key."""
    async with get_db_context() as session:
        try:
            new_key = await rotate_api_key(
                session=session, api_key_id=args.api_key_id, days_valid=args.days
            )

            print("\n" + "=" * 80)
            print("API KEY ROTATED SUCCESSFULLY")
            print("=" * 80)
            print(f"\nNew API Key: {new_key}")
            print(f"Old Key ID: {args.api_key_id} (deactivated)")
            print(f"Valid for: {args.days} days" if args.days else "Valid forever")
            print("\nWARNING: Save this key now! It cannot be retrieved later.")
            print("=" * 80 + "\n")
        except ValueError as e:
            print(f"Error: {e}")
            sys.exit(1)


def main() -> None:
    """Main entry point for CLI."""
    parser = argparse.ArgumentParser(
        description="Manage API keys for authentication",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # Create command
    create_parser = subparsers.add_parser("create", help="Create a new API key")
    create_parser.add_argument("user_id", type=int, help="User ID")
    create_parser.add_argument("name", type=str, help="Descriptive name for the key")
    create_parser.add_argument(
        "scopes",
        type=str,
        help="Comma-separated list of scopes (e.g., 'books:read,books:write')",
    )
    create_parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="Number of days until expiration (default: 365)",
    )

    # List command
    list_parser = subparsers.add_parser("list", help="List API keys for a user")
    list_parser.add_argument("user_id", type=int, help="User ID")

    # Revoke command
    revoke_parser = subparsers.add_parser("revoke", help="Revoke an API key")
    revoke_parser.add_argument("api_key_id", type=int, help="API Key ID to revoke")

    # Cleanup command
    subparsers.add_parser("cleanup", help="Deactivate expired API keys")

    # Rotate command
    rotate_parser = subparsers.add_parser(
        "rotate", help="Rotate an API key (create new, deactivate old)"
    )
    rotate_parser.add_argument("api_key_id", type=int, help="API Key ID to rotate")
    rotate_parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="Number of days until new key expires (default: 365)",
    )

    args = parser.parse_args()

    # Run appropriate command
    if args.command == "create":
        asyncio.run(cmd_create(args))
    elif args.command == "list":
        asyncio.run(cmd_list(args))
    elif args.command == "revoke":
        asyncio.run(cmd_revoke(args))
    elif args.command == "cleanup":
        asyncio.run(cmd_cleanup(args))
    elif args.command == "rotate":
        asyncio.run(cmd_rotate(args))


if __name__ == "__main__":
    main()

"""CLI entry point for Abs2Wyrm."""

import sys

from src.cli import run_cli


def main() -> int:
    """Run CLI and return exit code."""
    return run_cli()


if __name__ == "__main__":
    sys.exit(main())

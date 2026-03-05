"""
Argparse command registry for Abs2Wyrm CLI.

Provides a decorator-based command registration system for CLI commands
like import-all-books, export, backup, and restore.
"""

import logging
from argparse import ArgumentParser, Namespace
from collections.abc import Callable

logger = logging.getLogger(__name__)

CommandFunc = Callable[[Namespace], int]
CommandDecorator = Callable[[CommandFunc], CommandFunc]


class CommandRegistry:
    """Registry for CLI commands with argparse."""

    def __init__(self, prog: str = "abs2wyrm", description: str | None = None) -> None:
        self._commands: dict[str, CommandFunc] = {}
        self._parsers: dict[str, ArgumentParser] = {}
        self._aliases: dict[str, list[str]] = {}
        self._prog = prog
        self._description = description

    def command(
        self,
        name: str,
        help_text: str,
        aliases: list[str] | None = None,
    ) -> CommandDecorator:
        """
        Register a command with argparse.

        Args:
            name: Command name.
            help_text: Help text for the command.
            aliases: Optional list of command aliases.

        Returns:
            Decorator function.

        Example:
            @registry.command("import", "Import books from Audiobookshelf")
            def import_cmd(args: Namespace) -> int:
                ...
        """

        def decorator(func: CommandFunc) -> CommandFunc:
            self._commands[name] = func
            self._aliases[name] = aliases or []
            if aliases:
                for alias in aliases:
                    self._commands[alias] = func
            logger.debug(f"Registered command: {name}")
            return func

        return decorator

    def add_parser(
        self,
        name: str,
        help_text: str,
        description: str | None = None,
        aliases: list[str] | None = None,
    ) -> ArgumentParser:
        """
        Add a subparser for a command.

        Args:
            name: Command name.
            help_text: Help text for the command.
            description: Optional description.
            aliases: Optional list of command aliases.

        Returns:
            ArgumentParser for the command.
        """
        parser = ArgumentParser(
            prog=f"{self._prog} {name}",
            description=description or help_text,
            add_help=False,
        )
        self._parsers[name] = parser
        if aliases is not None:
            self._aliases[name] = aliases
        elif name not in self._aliases:
            self._aliases[name] = []
        return parser

    def _canonical_command_names(self) -> list[str]:
        """Return canonical command names in deterministic order."""
        if self._aliases:
            return sorted(self._aliases)
        return sorted(self._commands)

    def get_parser(self) -> ArgumentParser:
        """
        Get the main argument parser with all subcommands.

        Returns:
            Configured ArgumentParser.
        """
        parser = ArgumentParser(
            prog=self._prog,
            description=self._description or "Audiobookshelf to BookWyrm Sync CLI",
            add_help=True,
        )
        subparsers = parser.add_subparsers(dest="command", help="Available commands")

        for name in self._canonical_command_names():
            command_aliases = self._aliases.get(name, [])
            subparser = self._parsers.get(name)
            if subparser is None:
                subparsers.add_parser(
                    name,
                    help=f"Run {name}",
                    aliases=command_aliases,
                )
                continue

            help_text = subparser.description or ""
            subparsers.add_parser(
                name,
                help=help_text,
                description=subparser.description,
                aliases=command_aliases,
                parents=[subparser],
                add_help=True,
            )

        return parser

    def run(self, args: list[str] | None = None) -> int:
        """
        Parse arguments and run the appropriate command.

        Args:
            args: Command-line arguments (defaults to sys.argv).

        Returns:
            Exit code (0 for success, non-zero for failure).
        """
        parser = self.get_parser()
        try:
            parsed = parser.parse_args(args)
        except SystemExit as e:
            if getattr(e, "code", None) == 0:
                return 0
            return 1

        if not parsed.command:
            parser.print_help()
            return 1

        command_func = self._commands.get(parsed.command)
        if not command_func:
            logger.error(f"Unknown command: {parsed.command}")
            return 1

        try:
            return command_func(parsed)
        except Exception as e:
            logger.exception(f"Command '{parsed.command}' failed: {e}")
            return 1

    def has_command(self, name: str) -> bool:
        """Check if a command is registered."""
        return name in self._commands


_registry: CommandRegistry | None = None


def get_registry() -> CommandRegistry:
    """Get the global command registry instance."""
    global _registry
    if _registry is None:
        _registry = CommandRegistry()
    return _registry


def cli_command(
    name: str,
    help_text: str,
    aliases: list[str] | None = None,
) -> CommandDecorator:
    """
    Decorator to register a CLI command.

    Args:
        name: Command name.
        help_text: Help text for the command.
        aliases: Optional list of command aliases.

    Returns:
        Decorator function.

    Example:
        @cli_command("import-all-books", "Import all books from Audiobookshelf")
        def import_all_books_cmd(args: Namespace) -> int:
            ...
    """
    registry = get_registry()
    return registry.command(name, help_text, aliases)


def create_parser(
    name: str,
    help_text: str,
    description: str | None = None,
    aliases: list[str] | None = None,
) -> ArgumentParser:
    """
    Create a subparser for a command.

    Args:
        name: Command name.
        help_text: Help text.
        description: Optional description.

    Returns:
        ArgumentParser for the subcommand.
    """
    registry = get_registry()
    return registry.add_parser(name, help_text, description, aliases)


def run_cli(args: list[str] | None = None) -> int:
    """
    Run the CLI with the given arguments.

    Args:
        args: Command-line arguments (defaults to sys.argv).

    Returns:
        Exit code.
    """
    return get_registry().run(args)


def add_verbose_option(parser: ArgumentParser) -> None:
    """Add verbose flag to a parser."""
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )


def add_dry_run_option(parser: ArgumentParser) -> None:
    """Add dry-run flag to a parser."""
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying them",
    )


def add_output_option(
    parser: ArgumentParser,
    default: str | None = None,
    required: bool = False,
) -> None:
    """Add output path option to a parser."""
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=default,
        required=required,
        help="Output file or directory path",
    )

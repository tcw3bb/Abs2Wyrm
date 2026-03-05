"""Unit tests for CLI registry parser composition."""

from argparse import Namespace

from src.cli.registry import (
    CommandRegistry,
    add_dry_run_option,
    add_output_option,
    add_verbose_option,
)


def test_get_parser_preserves_registered_options_for_command_aliases() -> None:
    """Registry parser keeps alias and option parsing behavior."""
    registry = CommandRegistry()

    @registry.command("demo", "Demo command", aliases=["dm"])
    def demo_cmd(args: Namespace) -> int:
        return 0

    parser = registry.add_parser("demo", "Demo command", aliases=["dm"])
    add_verbose_option(parser)
    add_dry_run_option(parser)
    add_output_option(parser, default="demo.json")
    parser.add_argument("--count", type=int, default=1)

    result = registry.run(["dm", "--verbose", "--dry-run", "--count", "2"])
    assert result == 0

    parsed = registry.get_parser().parse_args(["dm", "--output", "out.json"])
    assert parsed.command == "dm"
    assert parsed.output == "out.json"

    assert registry.has_command("demo")
    assert registry.has_command("dm")
    assert registry._commands["demo"] is demo_cmd
    assert registry._commands["dm"] is demo_cmd


def test_get_parser_supports_command_without_custom_parser() -> None:
    """Registry parser can parse commands without added parser config."""
    registry = CommandRegistry()

    @registry.command("ping", "Ping command", aliases=["p"])
    def ping_cmd(args: Namespace) -> int:
        return 3

    assert registry.run(["ping"]) == 3
    assert registry.run(["p"]) == 3

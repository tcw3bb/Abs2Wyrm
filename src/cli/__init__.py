"""
Abs2Wyrm CLI module.

Provides command-line interface for import-all-books, export, backup, and restore operations.
"""

from .context import (
    CLIContext,
    ContextError,
    create_cli_context,
)
from .io_utils import (
    PathValidationError,
    atomic_write,
    atomic_write_json,
    ensure_directory,
    read_file_safely,
    safe_copy,
    validate_output_path,
)
from .registry import (
    CommandRegistry,
    add_dry_run_option,
    add_output_option,
    add_verbose_option,
    cli_command,
    create_parser,
    get_registry,
    run_cli,
)

__all__ = [
    "CLIContext",
    "ContextError",
    "create_cli_context",
    "PathValidationError",
    "atomic_write",
    "atomic_write_json",
    "ensure_directory",
    "read_file_safely",
    "safe_copy",
    "validate_output_path",
    "CommandRegistry",
    "add_dry_run_option",
    "add_output_option",
    "add_verbose_option",
    "cli_command",
    "create_parser",
    "get_registry",
    "run_cli",
]

# Import command modules for side-effect registration.
from .commands import (  # noqa: F401,E402
    backup_data,
    export_data,
    import_all_books,
    restore_data,
)

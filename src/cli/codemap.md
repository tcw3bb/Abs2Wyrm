# CLI Module Codemap

## Responsibility

Provides a command-line interface for Abs2Wyrm, enabling users to:

- **import-all-books**: Import finished audiobooks from Audiobookshelf to BookWyrm with period filtering, force/retry options, and backfill progress capabilities
- **export**: Export database content (mappings, sync history, stats) to JSON or CSV formats
- **backup**: Create timestamped SQLite backups with retention cleanup and scheduled execution
- **restore**: Restore database from backups with integrity verification and safety backups

## Design

### Command Registration Pattern
Uses a decorator-based command registration system via `CommandRegistry`:
- Commands register themselves at module load time using `@cli_command` decorator
- Parser configuration happens at module level before registration
- Global registry singleton managed via `get_registry()`

### Core Abstractions
- **CommandRegistry**: Manages command registration, argument parsing, and execution dispatch
- **CLIContext**: Dataclass holding runtime state (settings, DB session, verbose/dry-run flags)
- **create_cli_context**: Async context manager for context lifecycle with DB session
- **Report models**: Structured output (`ImportAllBooksReport`, `BookImportResult`) for consistent command results

### Safety Features
- Path validation with directory traversal protection and sensitive path blocking
- Atomic file writes using temp file + rename pattern
- SQLite integrity verification (PRAGMA checks) before restore/backup
- Confirmation prompts for destructive operations

## Flow

```
User runs CLI command
        |
        v
__main__.py: main() -> run_cli()
        |
        v
CommandRegistry.run(args)
        |
        +-- Parses arguments via ArgumentParser
        |
        +-- Dispatches to registered command function
        |
        v
Command function (e.g., import_all_books_cmd)
        |
        +-- Creates CLIContext via create_cli_context()
        |
        +-- Gets Settings via get_settings()
        |
        +-- Uses external clients (AudiobookshelfClient, BookWyrmClient)
        |
        +-- Accesses database via get_db_context() or context.get_db()
        |
        +-- Performs sync/export/backup operations
        |
        +-- Generates report and logs results
        |
        v
Returns exit code (0 = success, 1 = failure)
```

### Import Flow
```
import-all-books command
        |
        +-- Fetch all media progress from Audiobookshelf
        |
        +-- Filter by period (year/month/all)
        |
        +-- Query existing mappings from database
        |
        +-- For each book needing sync:
        |       +-- Fetch metadata from Audiobookshelf
        |       +-- Create/update mapping in BookWyrm
        |       +-- Sync reading progress
        |
        +-- Generate ImportAllBooksReport
        |
        v
Log summary and exit
```

## Integration

### Imports from Other Modules
- **src.config.settings**: Settings configuration via `get_settings()`
- **src.database.session**: Database context and session management
- **src.audiobookshelf.client**: Audiobookshelf API client
- **src.bookwyrm.client**: BookWyrm API client
- **src.sync.mapping_manager**: Book mapping creation
- **src.sync.progress_syncer**: Progress synchronization logic
- **src.matching.book_matcher**: Book matching algorithms

### Exported Public API
The `__init__.py` exposes:
- Command registry functions: `cli_command`, `create_parser`, `run_cli`, `get_registry`
- Context management: `CLIContext`, `create_cli_context`
- IO utilities: `atomic_write`, `atomic_write_json`, `validate_output_path`, `safe_copy`
- Report models: `ImportAllBooksReport`, `BookImportResult`, `PeriodType`

### Command Aliases
- `import-all-books`: aliases = ["import", "sync"]
- `export`: aliases = ["dump", "exp", "export-data"]
- `backup`: aliases = ["bak"]
- `restore`: aliases = ["rest"]

### Entry Points
- Direct: `python -m src.cli <command>`
- Installed CLI tool: `abs2wyrm <command>`

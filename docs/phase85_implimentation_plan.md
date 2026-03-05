# Phase 8.5: Import/Export Utilities - Implementation Plan

**Status**: Planning
**Created**: 2026-03-03
**Estimated Duration**: 6-10 hours
**Strategy**: Parallel subagents with non-overlapping file ownership

---

## Overview

Phase 8.5 delivers a production-ready CLI layer for import, export, backup, and restore operations.

The plan converts existing one-off scripts into a maintainable `src/cli` module with tests, reporting, and safe operational workflows.

---

## Current State (Observed)

### Already exists
- Standalone bulk sync script: `scripts/sync_finished_books.py`
- Wrapper script: `scripts/sync_finished_books.sh`
- Data models needed for export/reporting in `src/database/models.py`:
  - `BookMapping`
  - `SyncLog`
  - `SyncState`
  - `FailedSync`
- Dashboard query patterns in `src/api/dashboard.py` (reusable for stats export)

### Missing for Phase 8.5
- `src/cli/` package structure
- Import command with full backfill + structured report
- Export command for mappings/history/stats (JSON + CSV)
- Backup command with retention and optional schedule mode
- Restore command with integrity validation and safety checks
- CLI tests

---

## Goals

1. Create modular CLI package at `src/cli/`
2. Implement commands:
   - `import-all-books`
   - `export`
   - `backup`
   - `restore`
3. Add safe file/database handling
4. Provide machine-readable outputs (JSON/CSV)
5. Add unit + integration tests
6. Update docs and `MASTER_TODO.md` once implementation is complete

---

## Target CLI UX

```bash
# Import / backfill
python -m src.cli import-all-books --user-id 1 --period all --backfill-progress --report /data/reports/import_report.json

# Export
python -m src.cli export --type mappings --format csv --output /data/exports/mappings.csv
python -m src.cli export --type sync-history --format json --output /data/exports/sync_history.json
python -m src.cli export --type stats --format json --output /data/exports/stats.json

# Backup
python -m src.cli backup --output-dir /data/backups --retention-days 14
python -m src.cli backup --schedule daily --output-dir /data/backups --retention-days 30 --run-forever

# Restore
python -m src.cli restore --backup /data/backups/sync_20260303_120000.db --verify --create-safety-backup
```

---

## Proposed File Layout

```text
src/cli/
  __init__.py
  __main__.py
  registry.py
  context.py
  io_utils.py
  report_models.py
  commands/
    import_all_books.py
    export_data.py
    backup_data.py
    restore_data.py

tests/unit/cli/
  test_cli_entrypoint.py
  test_import_all_books.py
  test_export_data.py
  test_backup_data.py
  test_restore_data.py

tests/integration/
  test_cli_phase85_workflow.py
```

---

## Parallel Subagent Plan

MiniMax M2.5 command templates for each subagent are documented in `subagents.md`.
Use that runbook when dispatching tasks from the primary agent.

## Subagent A - CLI Foundation
**Files**
- `src/cli/__init__.py`
- `src/cli/__main__.py`
- `src/cli/registry.py`
- `src/cli/context.py`
- `src/cli/io_utils.py`
- `tests/unit/cli/test_cli_entrypoint.py`

**Responsibilities**
- Build command registration and argument parsing
- Implement shared runtime context (settings, DB session, user resolution)
- Implement safe common IO helpers (path checks, directory creation, atomic writes)
- Normalize errors and exit codes

## Subagent B - Import Command
**Files**
- `src/cli/commands/import_all_books.py`
- `src/cli/report_models.py` (import report models)
- `tests/unit/cli/test_import_all_books.py`

**Responsibilities**
- Refactor/port logic from `scripts/sync_finished_books.py`
- Support all-books import mode and progress backfill
- Reuse matching and sync services instead of duplicating logic
- Generate report with counts + per-book outcomes

## Subagent C - Export Command
**Files**
- `src/cli/commands/export_data.py`
- `tests/unit/cli/test_export_data.py`

**Responsibilities**
- Export mappings to JSON/CSV
- Export sync history to JSON/CSV
- Export aggregate stats to JSON
- Exclude secrets and sensitive data from outputs

## Subagent D - Backup/Restore Commands
**Files**
- `src/cli/commands/backup_data.py`
- `src/cli/commands/restore_data.py`
- `tests/unit/cli/test_backup_data.py`
- `tests/unit/cli/test_restore_data.py`
- Optional: `src/config/settings.py`, `src/config/validators.py`, `.env.example`

**Responsibilities**
- Create database backups safely
- Implement retention cleanup (`--retention-days`)
- Implement optional schedule loop (`hourly|daily|weekly`)
- Validate backup integrity before restore
- Support safety backup before restore

## Subagent E - Integration + Docs
**Files**
- `tests/integration/test_cli_phase85_workflow.py`
- `README.md`
- `TROUBLESHOOT.md`
- `MASTER_TODO.md`

**Responsibilities**
- Validate end-to-end CLI workflow
- Update docs and usage examples
- Record troubleshooting notes for any fixes
- Mark Phase 8.5 checklist complete when all acceptance criteria pass

---

## File Ownership Rules (Conflict Prevention)

- Only Subagent A edits `src/cli/registry.py` and `src/cli/__main__.py`
- Subagents B/C/D only edit their command + test files
- Subagent D owns any new backup/restore config fields
- Subagent E owns docs + checklist updates
- If shared file edits are required, route through designated owner only

---

## Security and Safety Requirements

- Never export encrypted credentials, API keys, session blobs, or secrets
- Validate all user-provided paths before file operations
- Prefer atomic writes for generated output files
- Restore must require explicit confirmation (or `--yes`)
- Emit warning when restoring while service may be active
- Keep import command `--dry-run` capable for safe previews

---

## Testing Plan

### Baseline
- `pytest tests/unit/test_mappings_api.py`
- `pytest tests/unit/test_dashboard.py`

### New tests
- `pytest tests/unit/cli -q`
- `pytest tests/integration/test_cli_phase85_workflow.py -q`

### Full verification (after integration)
- `pytest`

---

## Acceptance Criteria (Definition of Done)

- [ ] `src/cli` package exists and is runnable with `python -m src.cli`
- [ ] Import command supports backfill and report output
- [ ] Export command writes valid JSON/CSV for mappings/history/stats
- [ ] Backup command supports retention and optional schedule mode
- [ ] Restore command validates integrity and restores safely
- [ ] Unit tests for all commands are passing
- [ ] Integration workflow test is passing
- [ ] `README.md` CLI section updated
- [ ] `TROUBLESHOOT.md` updated with relevant fixes
- [ ] `MASTER_TODO.md` Phase 8.5 updated only after all checks pass

---

## Recommended Execution Order

1. Subagent A (foundation)
2. Subagents B, C, D in parallel
3. Subagent E integration + docs
4. Final verification and Phase 8.5 closeout

---

## Notes

- Prefer Python stdlib for CLI internals (`argparse`, `json`, `csv`, `sqlite3`, `pathlib`, `hashlib`).
- Keep command modules focused and testable (avoid one large script).
- Preserve backward compatibility with `scripts/sync_finished_books.py` during migration.

# MiniMax Subagent Runbook (Abs2Wyrm)

This is the canonical guide for spawning MiniMax M2.5 subagents for this repository.

## Model and command

- Primary model: `opencode/minimax-m2.5-free`
- Working directory: `/home/twebb/code/Abs2Wyrm`
- Required invocation pattern (non-interactive stdin):

```bash
echo "<detailed prompt>" | opencode run -m opencode/minimax-m2.5-free
```

Do not use the `task` tool when you explicitly want MiniMax M2.5.

## Call hardening updates (Mar 2026)

- Prefer heredoc over inline quoted `echo` for long prompts:

```bash
cat <<'EOF' | opencode run -m opencode/minimax-m2.5-free
<full prompt here>
EOF
```

- Keep each subagent prompt explicit about command contracts:
  - CLI names and aliases must match tests (`import-all-books`, `export`, `backup`, `restore`; keep `export-data` alias compatibility).
  - Programmatic functions expected by tests must remain available (`export_mappings`, `export_sync_logs`, `create_backup`, `cleanup_old_backups`, `restore_backup`).
  - Parser behavior must be deterministic for tests (`parse_args` should not terminate test runs unexpectedly).
- Require subagents to avoid updating status docs (`MASTER_TODO.md`, `TROUBLESHOOT.md`) until validation passes.
- Always run validation with repo venv Python, not system Python.

## Smoke tests (validated)

These were run successfully in this repository:

```bash
echo "You are a smoke test. Reply exactly: MINIMAX_TEST_OK_1" | opencode run -m opencode/minimax-m2.5-free
echo "You are a smoke test. Reply exactly: MINIMAX_TEST_OK_2" | opencode run -m opencode/minimax-m2.5-free
printf '%s\n' "MiniMax prompt transport test" "Return exactly: MINIMAX_TEST_OK_3" | opencode run -m opencode/minimax-m2.5-free
```

Expected outputs:
- `MINIMAX_TEST_OK_1`
- `MINIMAX_TEST_OK_2`
- `MINIMAX_TEST_OK_3`

## Phase 8.5 task split

Use the following non-overlapping ownership split (from `docs/phase85_implimentation_plan.md`):

1. Subagent A (CLI foundation)
2. Subagent B (import command)
3. Subagent C (export command)
4. Subagent D (backup + restore)
5. Subagent E (integration + docs)

### Subagent A - CLI foundation

Owned files:
- `src/cli/__init__.py`
- `src/cli/__main__.py`
- `src/cli/registry.py`
- `src/cli/context.py`
- `src/cli/io_utils.py`
- `tests/unit/cli/test_cli_entrypoint.py`

Command template:

```bash
echo "Task: Implement Phase 8.5 CLI foundation for Abs2Wyrm.
Work only on:
- src/cli/__init__.py
- src/cli/__main__.py
- src/cli/registry.py
- src/cli/context.py
- src/cli/io_utils.py
- tests/unit/cli/test_cli_entrypoint.py

Requirements:
1) Build argparse command registry for import-all-books/export/backup/restore.
2) Add shared runtime context for settings and database access.
3) Implement safe IO helpers for output path validation and atomic file writes.
4) Follow existing project patterns, type hints, and security rules.
5) Return a concise change summary and any follow-up needed from other subagents.

Do not edit any other files." | opencode run -m opencode/minimax-m2.5-free
```

### Subagent B - import command

Owned files:
- `src/cli/commands/import_all_books.py`
- `src/cli/report_models.py`
- `tests/unit/cli/test_import_all_books.py`

Command template:

```bash
echo "Task: Implement Phase 8.5 import-all-books command for Abs2Wyrm.
Work only on:
- src/cli/commands/import_all_books.py
- src/cli/report_models.py
- tests/unit/cli/test_import_all_books.py

Requirements:
1) Refactor logic from scripts/sync_finished_books.py into reusable command flow.
2) Support period selection and backfill-progress behavior.
3) Generate structured report output with totals and per-book status.
4) Reuse existing matching/sync modules instead of duplicating behavior.
5) Keep dry-run support and clear error handling.

Do not edit any other files." | opencode run -m opencode/minimax-m2.5-free
```

### Subagent C - export command

Owned files:
- `src/cli/commands/export_data.py`
- `tests/unit/cli/test_export_data.py`

Command template:

```bash
echo "Task: Implement Phase 8.5 export command for Abs2Wyrm.
Work only on:
- src/cli/commands/export_data.py
- tests/unit/cli/test_export_data.py

Requirements:
1) Export mappings to JSON and CSV.
2) Export sync history to JSON and CSV.
3) Export aggregate stats to JSON.
4) Ensure no secrets/credentials/session material are exported.
5) Include robust input validation and tests.

Do not edit any other files." | opencode run -m opencode/minimax-m2.5-free
```

### Subagent D - backup and restore

Owned files:
- `src/cli/commands/backup_data.py`
- `src/cli/commands/restore_data.py`
- `tests/unit/cli/test_backup_data.py`
- `tests/unit/cli/test_restore_data.py`
- Optional: `src/config/settings.py`, `src/config/validators.py`, `.env.example`

Command template:

```bash
echo "Task: Implement Phase 8.5 backup/restore commands for Abs2Wyrm.
Primary files:
- src/cli/commands/backup_data.py
- src/cli/commands/restore_data.py
- tests/unit/cli/test_backup_data.py
- tests/unit/cli/test_restore_data.py

Optional config files (only if needed):
- src/config/settings.py
- src/config/validators.py
- .env.example

Requirements:
1) Safe SQLite backup creation with timestamped filenames.
2) Retention cleanup via retention-days.
3) Optional schedule mode (hourly/daily/weekly) with run-forever loop.
4) Restore command with integrity verification and safety backup option.
5) Clear warnings for destructive operations and explicit confirmation paths.

Do not edit files outside this scope." | opencode run -m opencode/minimax-m2.5-free
```

### Subagent E - integration and docs

Owned files:
- `tests/integration/test_cli_phase85_workflow.py`
- `README.md`
- `TROUBLESHOOT.md`
- `MASTER_TODO.md`

Command template:

```bash
echo "Task: Complete Phase 8.5 integration and documentation updates for Abs2Wyrm.
Work only on:
- tests/integration/test_cli_phase85_workflow.py
- README.md
- TROUBLESHOOT.md
- MASTER_TODO.md

Requirements:
1) Add integration test covering import/export/backup/restore workflow.
2) Update README with CLI usage examples.
3) Record implementation issues/fixes in TROUBLESHOOT.md.
4) Update MASTER_TODO.md only for completed and verified Phase 8.5 items.

Do not edit any other files." | opencode run -m opencode/minimax-m2.5-free
```

## Execution order

1. Run Subagent A first.
2. Run Subagents B/C/D in parallel only after A completes.
3. Run Subagent E after B/C/D complete.
4. Primary agent reads all changed files and runs tests before merging.
5. Only after tests pass, update `MASTER_TODO.md` and `TROUBLESHOOT.md`.

## Primary-agent verification checklist

- Verify only owned files changed for each subagent.
- Run targeted tests per subagent scope.
- Run final integration test and full test pass as available.
- Ensure docs are updated and no secrets are committed.
- Use these Phase 8.5 validation commands:
  - `venv/bin/python -m pytest tests/unit/cli -q`
  - `venv/bin/python -m pytest tests/integration/test_cli_phase85_workflow.py -q`

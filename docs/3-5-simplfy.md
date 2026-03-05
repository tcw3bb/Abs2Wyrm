# Findings 3-5 Simplify Plan (Subagent-Ready)

## Scope

This plan addresses code-quality findings **3 through 5** from the weekly review:

1. `src/cli/registry.py` relies on private argparse internals.
2. Several modules are too large and need decomposition for maintainability.
3. `import-all-books` depends on private Audiobookshelf client internals.

Out of scope for this plan: restore-flow behavior bugs from findings 1-2.

---

## Outcomes

- Remove argparse private-API usage in `src/cli/registry.py`.
- Reduce large command/API files into smaller, focused modules.
- Replace private ABS client access (`_get_http_session`, `_token`) with public API usage.
- Preserve current CLI behavior and test compatibility.
- Keep functions under ~50 lines where practical and new files under ~300 lines.

---

## Parallel Work Split

Use non-overlapping ownership to avoid merge conflicts.

### Subagent A - CLI Registry Hardening

**Owns files**
- `src/cli/registry.py`
- `tests/unit/cli/test_cli_entrypoint.py`
- `tests/unit/cli/test_registry.py` (new)

**Tasks**
- Refactor parser composition to supported argparse APIs only.
- Remove direct use of `_actions` and `_option_string_actions`.
- Add tests that assert command aliases/options still parse correctly.

**Validation**
- `venv/bin/python -m pytest tests/unit/cli/test_cli_entrypoint.py tests/unit/cli/test_registry.py -q`

---

### Subagent B - Import Command Decomposition + Public ABS API

**Owns files**
- `src/cli/commands/import_all_books.py`
- `src/audiobookshelf/client.py`
- `tests/unit/cli/test_import_all_books.py`
- `tests/unit/test_audiobookshelf_client.py`

**Tasks**
- Add a public Audiobookshelf client method for progress retrieval.
- Replace private usage of `_get_http_session` and `_token` in import command.
- Split `import_all_books.py` into smaller helpers (analysis, fetch, sync orchestration).
- Keep CLI flags, aliases, and report outputs backward compatible.

**Validation**
- `venv/bin/python -m pytest tests/unit/cli/test_import_all_books.py tests/unit/test_audiobookshelf_client.py -q`

---

### Subagent C - Export Command Decomposition

**Owns files**
- `src/cli/commands/export_data.py`
- `src/cli/commands/export_helpers.py` (new)
- `tests/unit/cli/test_export_data.py`

**Tasks**
- Move serialization/sanitization/query formatting helpers into dedicated module.
- Keep top-level command function orchestration-focused.
- Preserve exported schema/field names and security guarantees (no secrets exported).

**Validation**
- `venv/bin/python -m pytest tests/unit/cli/test_export_data.py -q`

---

### Subagent D - Backup/Restore Module Decomposition

**Owns files**
- `src/cli/commands/backup_data.py`
- `src/cli/commands/restore_data.py`
- `src/cli/commands/backup_restore_common.py` (new)
- `tests/unit/cli/test_backup_data.py`
- `tests/unit/cli/test_restore_data.py`

**Tasks**
- Extract shared filesystem/validation/report helpers.
- Reduce long command functions into discrete, testable steps.
- Preserve all existing command semantics.

**Validation**
- `venv/bin/python -m pytest tests/unit/cli/test_backup_data.py tests/unit/cli/test_restore_data.py -q`

---

### Subagent E - Dashboard API Decomposition

**Owns files**
- `src/api/dashboard.py`
- `src/api/dashboard_queries.py` (new)
- `src/api/dashboard_serializers.py` (new)
- `tests/unit/test_dashboard.py`

**Tasks**
- Move query-building and response-shaping logic out of router handlers.
- Keep endpoint contracts and auth behavior unchanged.
- Add/adjust unit tests to cover extracted components.

**Validation**
- `venv/bin/python -m pytest tests/unit/test_dashboard.py -q`

---

### Subagent F - Integration + Docs Finalization (Run Last)

**Owns files**
- `tests/integration/test_cli_phase85_workflow.py` (or equivalent CLI integration tests)
- `MASTER_TODO.md`
- `TROUBLESHOOT.md`

**Tasks**
- Add/update integration coverage for refactored CLI flows.
- Update `MASTER_TODO.md` with completed simplify items.
- Add troubleshooting entries for each resolved quality issue (Symptom, Root Cause, Solution, Status).

**Validation**
- `venv/bin/python -m pytest tests/integration/test_cli_phase85_workflow.py -q`

---

## Execution Order

1. **Prep (Primary agent only)**
   - Create/activate venv and install deps.
   - Run baseline targeted tests for impacted areas.
2. **Wave 1 (parallel)**
   - Run Subagents A, C, D, E in parallel.
3. **Wave 2 (parallel where safe)**
   - Run Subagent B (can run in parallel with Wave 1, but merge after A to reduce CLI conflict risk).
4. **Wave 3 (sequential)**
   - Resolve merge conflicts (if any), run full impacted test matrix.
5. **Wave 4 (final)**
   - Run Subagent F for docs + integration updates after code is green.

---

## Merge and Verification Checklist (Primary Agent)

- Verify each subagent only changed owned files.
- Run formatting/lint/type checks on touched code:
  - `venv/bin/python -m black src/ tests/`
  - `venv/bin/python -m mypy src/`
  - `venv/bin/python -m flake8 src/ tests/`
- Run targeted test suites per subagent.
- Run final smoke pass:
  - `venv/bin/python -m pytest tests/unit/cli -q`
  - `venv/bin/python -m pytest tests/unit/test_dashboard.py -q`
- Confirm no secrets were added and `.env` remains ignored.

---

## Copy-Paste Prompt Template for Each Subagent

```text
Task: <subagent name>

Repository: /home/twebb/code/Abs2Wyrm

Work only on these files:
- <owned files>

Goals:
1) <goal 1>
2) <goal 2>
3) Keep behavior backward compatible unless explicitly noted.

Constraints:
- Follow project style/security rules in AGENTS.md.
- Do not edit files outside ownership.
- Keep functions small and readable.
- Do not update MASTER_TODO.md or TROUBLESHOOT.md unless you are Subagent F.

Required output:
- Brief change summary
- Risks/edge cases
- Exact tests run and results
```

---

## Risks and Mitigations

- **Risk:** parser refactor changes CLI parsing behavior.
  **Mitigation:** add parser regression tests before/with refactor.

- **Risk:** module split causes import cycles.
  **Mitigation:** keep shared helpers in leaf modules with no command imports.

- **Risk:** ABS public method changes behavior for auth/session handling.
  **Mitigation:** add client-level tests and preserve request paths/headers.

- **Risk:** large parallel changes increase merge friction.
  **Mitigation:** strict file ownership + wave-based merge order.

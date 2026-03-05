# Security Code Review - March 5, 2026

## Overview

Comprehensive security audit of the Abs2Wyrm project (Audiobookshelf-to-BookWyrm sync service) conducted against secure coding rule sets for all languages and technologies used in the project.

**Rule sets applied:** Python, JavaScript, SQL, Docker, FastAPI
**Source:** `/home/twebb/code/claude-secure-coding-rules/rules/`

---

## Executive Summary

| Domain   | Rules | PASS | PARTIAL | FAIL | N/A |
|----------|-------|------|---------|------|-----|
| Python   | 10    | 8    | 1       | 1    | 0   |
| JavaScript | 10 | 5    | 1       | 1    | 3   |
| SQL      | 8     | 4    | 4       | 0    | 0   |
| Docker   | 12    | 11   | 1       | 0    | 0   |
| FastAPI  | 9     | 9    | 0       | 0    | 0   |
| **Total** | **49** | **37** | **7** | **2** | **3** |

**Overall posture:** Strong. 37 of 46 applicable rules pass cleanly. The two FAILs (stack trace exposure in Python, XSS via innerHTML in JavaScript) are the highest priority items. The 7 PARTIALs are mostly low-severity edge cases or dev-only tooling.

---

## Critical Findings (Action Required)

### FAIL-1: Stack Trace Exposure (CWE-209) -- HIGH

**Domain:** Python
**Severity:** HIGH (API endpoint) / MEDIUM (health checks)

| Location | Issue |
|----------|-------|
| `src/api/helpers.py:103` | `detail=str(e)` passes raw `ValueError` messages directly to API clients in `HTTPException` |
| `src/monitoring/health.py:106` | `str(e)` in health check response exposes internal hostnames/IPs |
| `src/monitoring/health.py:148` | Same pattern in another health check endpoint |

**Remediation:**
- `helpers.py:103` -- Replace `detail=str(e)` with a generic message (e.g., `detail="Invalid request parameters"`); log the real error server-side.
- `health.py:106,148` -- Replace `str(e)` with a generic `"check failed"` message; log full exception with `logger.error(...)`.

---

### FAIL-2: XSS via innerHTML (CWE-79) -- HIGH/CRITICAL

**Domain:** JavaScript
**Severity:** CRITICAL (onclick breakout), HIGH (innerHTML injection)

6 locations in `src/static/js/app.js` construct HTML by string concatenation and assign to `innerHTML` without escaping user-controlled or external data:

| Lines | Function | Injected Data | Risk |
|-------|----------|---------------|------|
| 27-32 | `renderUserSelector()` | `user.username` | HIGH -- usernames from DB |
| 89-99 | `renderMappings()` | mapping IDs | HIGH -- IDs from DB |
| 153-165 | `renderUnmatchedBooks()` | `book.title`, `book.author`, `book.isbn` | HIGH -- external data from Audiobookshelf |
| **160** | `renderUnmatchedBooks()` | onclick with single-quote delimited string | **CRITICAL** -- single quote in book title breaks out of JS string context |
| 228-236 | `renderSearchResults()` | search result fields | HIGH -- external data from BookWyrm |
| **229** | `renderSearchResults()` | onclick with single-quote delimited string | **CRITICAL** -- same breakout risk |

**Note on CSP:** The project sets `Content-Security-Policy: script-src 'self'` via middleware, which would block inline event handlers (`onclick`). This means the `onclick` attributes are likely already non-functional under CSP enforcement, suggesting a latent bug in addition to the security issue.

**Remediation:**
1. Create a `escapeHtml()` utility function that escapes `&`, `<`, `>`, `"`, `'`.
2. Escape all dynamic values before inserting into HTML strings.
3. Replace inline `onclick` handlers with `addEventListener()` to comply with CSP.
4. Alternatively, refactor to use `document.createElement()` + `textContent` instead of innerHTML.

---

## Partial Findings (Low Priority)

### PARTIAL-1: Path Traversal (CWE-22) -- LOW

**Domain:** Python

| Location | Issue |
|----------|-------|
| `src/config/validators.py:56` | Encryption key file path read without traversal validation (mitigated: path comes from env var, not user input) |
| `src/cli/commands/backup_restore_common.py:147-149` | Fallback path join bypasses traversal validation (mitigated: CLI-only, not API-exposed) |
| `src/cli/commands/restore_data.py:408` | Programmatic path without validation (mitigated: CLI-only) |
| `src/cli/commands/backup_data.py:344` | Programmatic path without validation (mitigated: CLI-only) |

**Risk:** LOW. All paths are either sourced from environment variables or CLI arguments, not from untrusted API input. The project's `src/utils/path_validator.py` is used in API paths.

---

### PARTIAL-2: Dependencies (CWE-1104) -- LOW

**Domain:** JavaScript

`jscpd` is pinned with caret range `^4.0.5` in dev dependencies. This is dev-only tooling and poses minimal risk to production.

---

### PARTIAL-3: Least Privilege / Row-Level Security (CWE-250) -- MEDIUM

**Domain:** SQL

Row-Level Security (RLS) policies exist but only apply to PostgreSQL. SQLite (the default development database) has no row-level isolation. The `require_user_access()` FastAPI dependency provides application-layer enforcement, but a compromised direct DB connection would bypass it.

Additionally, `scripts/setup_test_user.py` stores an unencrypted API key (see PARTIAL-4).

---

### PARTIAL-4: Sensitive Data Protection (CWE-312) -- HIGH

**Domain:** SQL

| Location | Issue |
|----------|-------|
| `scripts/setup_test_user.py:41` | Stores `ABS_API_KEY` as raw unencrypted string in database |
| `scripts/setup_test_user.py:53` | Same -- plaintext API key insertion |

The production code path (`src/auth/`) properly encrypts API keys with Fernet before storage. This issue is isolated to the test setup script but could lead to credentials in test databases being exposed.

**Remediation:** Update the test setup script to use the same Fernet encryption path as production code.

---

### PARTIAL-5: Query Result Limits (CWE-770) -- MEDIUM

**Domain:** SQL

API endpoints have proper pagination via Pydantic-validated `limit`/`offset` parameters. However, CLI export commands in `src/cli/commands/export_helpers.py:113-125` execute unbounded `SELECT` queries without `LIMIT`. On a large database, this could cause memory exhaustion.

**Remediation:** Add a configurable batch size / streaming approach to CLI export queries.

---

### PARTIAL-6: Database Configuration (CWE-16) -- LOW

**Domain:** SQL

No SSL enforcement for PostgreSQL connections. The connection string accepts `sslmode` but doesn't require it. SQLite has no encryption-at-rest. Both are acceptable for local/dev but should be hardened for production deployments over untrusted networks.

---

### PARTIAL-7: Image Signing (Docker) -- LOW

**Domain:** Docker

Cosign signing scripts exist at `scripts/sign-image.sh` and `scripts/verify-image.sh` but are not integrated into the CI/CD pipeline (`Makefile`, GitHub Actions). Additionally, `sign-image.sh:29` has an unquoted variable that could cause word-splitting issues.

**Remediation:** Integrate signing into CI/CD and quote all variables in shell scripts.

---

## Passing Rules Summary

### Python (8/10 PASS)
- No pickle or unsafe YAML deserialization
- No subprocess with `shell=True` or unsanitized input
- Secure random via `secrets` module (not `random`)
- bcrypt password hashing with 12+ rounds
- Parameterized queries throughout (SQLAlchemy ORM)
- URL scheme validation (HTTPS enforcement, SSRF protection)
- No cookies (API key auth model)
- Input validation on all API boundaries

### JavaScript (5/10 PASS, 3 N/A)
- No `eval()`, `Function()`, or dynamic code execution
- No `fs` operations (browser-only JS)
- No prototype pollution patterns
- Fetch requests use relative URLs (same-origin)
- No sensitive data in `localStorage`/`sessionStorage`
- N/A: Node.js server, npm audit (browser JS only), TypeScript (not used)

### SQL (4/8 PASS)
- All queries use parameterized statements via SQLAlchemy ORM
- Migrations use Alembic with proper transaction handling
- Connection pooling configured with appropriate limits
- Backup/restore uses safe serialization (JSON, not pickle)

### Docker (11/12 PASS)
- Base images pinned to SHA256 digests with weekly auto-update via Renovate
- Multi-stage builds separate build and runtime
- Non-root user (`appuser`) with minimal permissions
- No secrets in build args or layers
- Trivy vulnerability scanning in CI pipeline
- Read-only root filesystem (`read_only: true`)
- All capabilities dropped (`cap_drop: ALL`)
- Health checks configured
- Resource limits (memory, CPU) set in compose
- Comprehensive `.dockerignore` excludes secrets, tests, docs
- No `latest` tag in production images

### FastAPI (9/9 PASS)
- Pydantic validation on all request models with `max_length` constraints
- Path parameters bounded with `gt=0, le=2147483647`
- bcrypt(12) API key authentication
- Rate limiting on all endpoints via middleware
- `require_user_access()` dependency prevents IDOR on all user-scoped routes
- SQLAlchemy ORM used exclusively (no raw SQL)
- `response_model` on all endpoints excludes sensitive fields
- Environment-aware error handling (detailed errors only in development)
- CORS rejects wildcard origins at startup with validation

---

## Recommendations (Priority Order)

1. **Fix innerHTML XSS in `app.js`** -- CRITICAL. Add HTML escaping utility, replace all innerHTML concatenation, switch from `onclick` to `addEventListener()`. This is the single highest-risk finding.

2. **Fix stack trace exposure in `helpers.py` and `health.py`** -- HIGH. Replace `str(e)` in HTTP responses with generic messages. Log real errors server-side.

3. **Encrypt API key in test setup script** -- HIGH. Update `scripts/setup_test_user.py` to use Fernet encryption matching production code path.

4. **Add query limits to CLI export commands** -- MEDIUM. Implement batch processing in `export_helpers.py` to prevent memory exhaustion.

5. **Enforce PostgreSQL SSL in production** -- LOW. Add `sslmode=require` to production connection configuration.

6. **Integrate image signing into CI/CD** -- LOW. Add Cosign signing step to GitHub Actions workflow.

7. **Quote shell variables in signing scripts** -- LOW. Fix `sign-image.sh:29`.

---

## Methodology

Each domain was reviewed by a dedicated subagent with access to the full codebase and the corresponding CLAUDE.md rule set from the secure coding rules repository. Reviews checked every rule in the applicable set against actual code, not just configuration or documentation.

**Rule sources:**
- `claude-secure-coding-rules/rules/languages/python/CLAUDE.md`
- `claude-secure-coding-rules/rules/languages/javascript/CLAUDE.md`
- `claude-secure-coding-rules/rules/languages/sql/CLAUDE.md`
- `claude-secure-coding-rules/rules/containers/docker/CLAUDE.md`
- `claude-secure-coding-rules/rules/backend/fastapi/CLAUDE.md`

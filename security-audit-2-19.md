# Security Audit Report — Abs2Wyrm
**Date:** 2026-02-19
**Auditor:** Claude Code (Parallel Sub-Agent Analysis)
**Rules Source:** `/mnt/c/Users/Tom Webb/code/claude-secure-coding-rules`
**Scope:** All languages and infrastructure used in the project

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Audit Coverage](#2-audit-coverage)
3. [Python Security Audit](#3-python-security-audit)
4. [Docker / Container Security Audit](#4-docker--container-security-audit)
5. [FastAPI Framework Security Audit](#5-fastapi-framework-security-audit)
6. [SQL / Database Security Audit](#6-sql--database-security-audit)
7. [Core & CI/CD Infrastructure Security Audit](#7-core--cicd-infrastructure-security-audit)
8. [Master Findings Table](#8-master-findings-table)
9. [Remediation Priority Roadmap](#9-remediation-priority-roadmap)
10. [Strengths Summary](#10-strengths-summary)

---

## 1. Executive Summary

This report presents findings from a comprehensive security audit of the **Abs2Wyrm** project (Audiobookshelf-to-BookWyrm sync service). Five parallel sub-agents evaluated the codebase against the full rule set from the `claude-secure-coding-rules` repository, covering Python, Docker, FastAPI, SQL/database, and core CI/CD infrastructure.

### Overall Risk Rating: **MEDIUM**

| Severity | Count | Categories |
|---|---|---|
| **Critical** | 1 | CI/CD supply chain |
| **High** | 9 | Docker (3), Python (1), SQL (2), CI/CD (3) |
| **Medium** | 13 | FastAPI (3), Docker (2), Python (2), SQL (3), CI/CD (3) |
| **Low** | 28 | Distributed across all categories |
| **Total Findings** | **51** | — |

### Key Takeaway

The **application code demonstrates a high security standard**. Bcrypt with 12 rounds, Fernet encryption at rest, SSRF protection with DNS resolution, CORS wildcard rejection, comprehensive audit logging, rate limiting, and sanitized error responses are all correctly implemented. The most significant gaps are in the **CI/CD pipeline** (floating action references, no pipeline failure gates) and **PostgreSQL RLS configuration** (table name typo, missing table). These are fixable in hours, not days.

---

## 2. Audit Coverage

| Domain | Rules File | Files Audited | Rules Checked |
|---|---|---|---|
| Python | `rules/languages/python/CLAUDE.md` | 87 Python files in `src/` | 10 rules |
| Docker | `rules/containers/docker/CLAUDE.md` + `_core/` | Dockerfile, docker-compose.yml, .dockerignore, CI workflows | 23 rules |
| FastAPI | `rules/backend/fastapi/CLAUDE.md` | All API, middleware, schema, auth files | 12 rules |
| SQL/Database | `rules/languages/sql/CLAUDE.md` | `src/database/`, `src/api/`, `src/services/`, migrations | 8 rules |
| Core/CI-CD | `rules/_core/*.md` + `rules/cicd/` | .gitignore, requirements, pyproject.toml, `.github/workflows/`, config, middleware, auth | 22 rule categories |

---

## 3. Python Security Audit

### Rules Evaluated
| Rule | Level | CWE | Result |
|---|---|---|---|
| Avoid pickle / unsafe YAML deserialization | strict | CWE-502 | COMPLIANT |
| Use subprocess safely | strict | CWE-78 | COMPLIANT |
| Prevent path traversal | strict | CWE-22 | COMPLIANT |
| Secure temporary files | warning | CWE-377 | **VIOLATION** |
| Use cryptographically secure random numbers | strict | CWE-330 | COMPLIANT |
| Hash passwords correctly | strict | CWE-916 | **VIOLATION (architectural)** |
| Use parameterized queries | strict | CWE-89 | COMPLIANT |
| Validate URL schemes (SSRF) | strict | CWE-918 | **VIOLATION (minor)** |
| Set secure cookie attributes | strict | CWE-614 | COMPLIANT (N/A) |
| Do not expose stack traces to clients | warning | CWE-209 | **VIOLATION** |

### Compliant Areas

- **No pickle/unsafe deserialization** — all external data uses `json.loads()` or `BeautifulSoup(html, "lxml")`
- **No subprocess usage** — no `os.system`, `subprocess`, or shell execution anywhere
- **Path traversal prevention** — `src/utils/path_validator.py` blocks `..`, null bytes, and writes to system directories; wired into startup config validation
- **CSPRNG** — `random` module is never imported; all security tokens use `secrets.token_urlsafe()` or `secrets.token_hex()`
- **API key hashing** — bcrypt with 12 rounds (`bcrypt.gensalt(rounds=12)`), raw keys never stored
- **Parameterized queries** — 100% SQLAlchemy ORM; no SQL string formatting found
- **SSRF protection** — `src/utils/ssrf_protection.py` blocks private IPs, loopback, cloud metadata endpoints with DNS resolution
- **Stack trace hiding** — global exception handler returns `"An unexpected error occurred"` in production; Pydantic error sanitizer strips internal file paths

### Findings

#### PY-01 — Insecure Temporary File (Persistent, Predictable Name)
**Severity: Medium** | CWE-377

**File:** `src/bookwyrm/client.py:667–675`

```python
with tempfile.NamedTemporaryFile(
    mode="w", suffix=".html", delete=False, prefix="bookwyrm_debug_"
) as f:
    f.write(confirm_html)
    logger.error(f"No form action found. Saved HTML to {f.name} for inspection")
```

`delete=False` creates a persistent temp file never cleaned up. The predictable prefix (`bookwyrm_debug_`) and the HTML content (which may contain CSRF tokens or session data) are exposed. The file path is also logged, revealing the server's filesystem layout.

**Fix:** Use `delete=True` (default) or a `TemporaryDirectory()` context manager. Remove this debug code path from production builds.

---

#### PY-02 — Dev Mode Returns Raw Exception Messages in HTTP Response
**Severity: Medium** | CWE-209

**File:** `src/utils/error_formatter.py:74–76`

```python
if _is_dev_mode():
    response["message"] = str(exc)       # Raw exception detail in response body
    response["exception_type"] = type(exc).__name__
```

When `DEV_MODE=true`, raw exception strings (potentially including database URLs, file paths, partial credentials) are returned to HTTP clients. Not a risk in production, but the risk of accidentally setting `DEV_MODE=true` in staging/production is real, and the documentation does not warn about this.

**Fix:** Add a startup warning log when `DEV_MODE=true`. Document explicitly that this setting must never be enabled outside of isolated local development.

---

#### PY-03 — Health/Status Endpoints Return `str(e)` to Unauthenticated Callers
**Severity: Low** | CWE-209

**File:** `src/api/health.py:250–256`, `src/monitoring/health.py:68–71`

```python
except Exception as e:
    return {"connected": False, "status": "error", "error": str(e)}
```

Database connection error strings (which may include the database URL, driver version, file paths) are returned in the body of unauthenticated health endpoints (`/health/ready`, `/status`).

**Fix:** Return `"error": "database_unavailable"` (generic string) to clients; log `str(e)` server-side only.

---

#### PY-04 — BookWyrm User Passwords Use Reversible Encryption (Architectural)
**Severity: High** | CWE-916

**File:** `src/database/encryption.py`, `src/database/models.py:43–46`

BookWyrm and ABS user passwords are Fernet-encrypted (reversible) rather than bcrypt-hashed (irreversible). This is an architectural constraint: the service must replay plaintext credentials to authenticate against both services. However, a compromised `ENCRYPTION_KEY` reveals all stored user passwords in plaintext.

**Accepted Risk / Mitigations:**
- Document this constraint explicitly in SECURITY.md
- Store `ENCRYPTION_KEY` in Docker secrets or a secrets manager, not a `.env` file on disk
- Ensure `LEGACY_ENCRYPTION_KEYS` key rotation mechanism is used regularly
- The existing startup check (`src/config/validators.py`) already validates the key is a valid Fernet key and rejects placeholder values

---

#### PY-05 — Playwright `bypass_anubis_with_playwright()` Does Not Pre-Validate URL
**Severity: Low** | CWE-918

**File:** `src/bookwyrm/anubis_playwright.py:20–22`

The `url` parameter is passed to `page.goto(url)` without scheme validation. In practice the URL comes from validated settings, but the function's public interface accepts any string including `file://` URLs which the headless browser would follow.

**Fix:** Call `ssrf_protection.validate_url(url)` before `page.goto()`.

---

#### PY-06 — Stack Traces Logged via `traceback.format_exc()` (Internal)
**Severity: Low** | CWE-209

**File:** `src/lifecycle.py:104, 114, 138`

`logger.error(traceback.format_exc())` is called three times. Stack traces in logs may include sensitive data if log sanitizer is not applied to all handlers.

**Fix:** Rely on `exc_info=True` in log calls instead of manually calling `traceback.format_exc()`.

---

#### PY-07 — `str(e)` Included Redundantly in Log Format String
**Severity: Low** | CWE-209

**File:** `src/app_factory.py:186–190`

```python
logger.error(f"Request failed: ... Error: {str(e)}", exc_info=True)
```

`str(e)` + `exc_info=True` are redundant and the former may bypass the log sanitizer for some handlers.

**Fix:** Remove `str(e)` from the format string; `exc_info=True` captures the full exception.

---

#### PY-08 — Temp File Path Leaked in Log Message
**Severity: Low** | CWE-209 / CWE-377

**File:** `src/bookwyrm/client.py:672–675`

The absolute filesystem path of the temporary debug file is logged, exposing the server's directory layout.

**Fix:** Log only the filename, not the full path. (Overlaps with PY-01.)

---

#### PY-09 — Unauthenticated `/status` and `/health/ready` Endpoints
**Severity: Low** | CWE-209

**File:** `src/api/health.py:50–256`

`/status`, `/health/ready` have no authentication dependency. Standard liveness endpoints (`/health`, `/health/live`) should remain public, but detailed status and readiness endpoints expose internal topology.

**Fix:** Apply `Depends(verify_api_key)` to `/status` and `/health/ready`. Keep `/health` and `/health/live` unauthenticated.

---

### Python Summary

| Severity | Count |
|---|---|
| High | 1 (architectural) |
| Medium | 2 |
| Low | 6 |

---

## 4. Docker / Container Security Audit

### Rules Evaluated (23 total)

| Category | Result |
|---|---|
| Multi-stage builds | COMPLIANT |
| SHA256 image pinning | COMPLIANT |
| Non-root user | COMPLIANT |
| Health checks | COMPLIANT |
| Resource limits (CPU/memory/PIDs) | COMPLIANT |
| Drop all capabilities | COMPLIANT (partial — re-adds unnecessary caps) |
| no-new-privileges | COMPLIANT |
| No secrets hardcoded | COMPLIANT |
| .dockerignore coverage | COMPLIANT (minor gap) |
| .env excluded from git | COMPLIANT |
| Vulnerability scanning in CI | COMPLIANT (no fail gate) |
| Read-only root filesystem | **VIOLATION** |
| seccomp profile | **VIOLATION** |
| Minimal base image | **VIOLATION (partial)** |
| Log driver configuration | **VIOLATION** |
| Content trust / image signing | **VIOLATION** |

### Compliant Areas

- **Multi-stage build** — builder stage uses `gcc` and venv; runtime stage copies only `/opt/venv`
- **SHA256 pinning** — both `FROM` directives pin by digest; `update-images.yml` automates weekly digest updates
- **Non-root user** — `appuser` (UID 1000) created and activated; data directories chowned at build time
- **Health checks** — defined in both Dockerfile (lines 87–88) and docker-compose.yml (lines 109–114)
- **Resource limits** — CPU `2.0`, memory `2G`, PIDs `500`, memory reservation `512M` all configured
- **Capabilities** — `cap_drop: - ALL` present
- **no-new-privileges** — `security_opt: - no-new-privileges:true` set
- **Secrets** — all sensitive values use `${VAR}` env substitution; no hardcoded credentials
- **tmpfs mounts** — `/tmp`, `/var/tmp`, `/run` configured with size and mode constraints

### Findings

#### DK-01 — Read-Only Root Filesystem Disabled (Commented Out)
**Severity: High**

**File:** `docker-compose.yml:42`

```yaml
# read_only: true  # Temporarily disabled for debugging
```

`read_only: true` is commented out. The tmpfs mounts are already in place. This is a one-line fix.

**Fix:** Uncomment `read_only: true`. Test that the application writes only to `/data` (volume-mounted) and `/tmp` (tmpfs).

---

#### DK-02 — `seccomp:unconfined` Disables All Syscall Filtering
**Severity: High**

**File:** `docker-compose.yml:30`

```yaml
security_opt:
  - no-new-privileges:true
  - seccomp:unconfined      # Exposes full kernel syscall surface
```

`seccomp:unconfined` removes all kernel syscall filtering. Docker's default seccomp profile blocks ~44 dangerous syscalls (`ptrace`, `reboot`, `kexec_load`, etc.).

**Fix:** Remove the `seccomp:unconfined` line entirely to restore Docker's default profile, or supply a custom restrictive profile.

---

#### DK-03 — Unnecessary Capabilities Re-Added After `cap_drop: ALL`
**Severity: High**

**File:** `docker-compose.yml:35–39`

```yaml
cap_add:
  - NET_BIND_SERVICE   # App binds to 8000 (not <1024) — not needed
  - CHOWN              # chown done at build time — not needed at runtime
  - SETGID             # App runs as fixed UID 1000 — not needed
  - SETUID             # App runs as fixed UID 1000 — not needed
```

None of these capabilities are required at runtime. `SETUID`/`SETGID` enable privilege escalation via setuid/setgid binaries.

**Fix:** Remove all `cap_add` entries.

---

#### DK-04 — Trivy Scan Does Not Fail CI on Findings
**Severity: Medium**

**File:** `.github/workflows/security-scan.yml:19–24`

```yaml
- uses: aquasecurity/trivy-action@master
  with:
    severity: 'CRITICAL,HIGH'
    # Missing: exit-code: '1'
```

Without `exit-code: '1'`, Trivy always exits 0 — the scan is purely informational.

**Fix:** Add `exit-code: '1'` and `ignore-unfixed: true`. Also pin the action to a full SHA (see CI-CD-01).

---

#### DK-05 — `python:3.11-slim` Base Image Contains Shell and Package Manager
**Severity: Medium**

**File:** `Dockerfile:28`, `Dockerfile:56`

`python:3.11-slim` includes `/bin/bash`, `apt-get`, and many utilities. The user `appuser` is created with `/bin/bash` as their shell. A distroless or Alpine image would reduce attack surface significantly.

**Partial fix (immediate):** Change `useradd -s /bin/bash appuser` to `useradd -s /sbin/nologin appuser`.

**Long-term fix:** Evaluate separating Playwright (which requires many Debian system libs) into a sidecar container, allowing the main app to use a more minimal base.

---

#### DK-06 — Duplicate `curl` Installation in Dockerfile
**Severity: Low**

**File:** `Dockerfile:31` and `Dockerfile:33–53`

`curl` is installed twice in two separate `RUN` layers, creating an unnecessary intermediate layer and bloating image size.

**Fix:** Consolidate into a single `apt-get install` block.

---

#### DK-07 — No Logging Driver Configuration
**Severity: Low**

**File:** `docker-compose.yml` — no `logging:` stanza

Without explicit log driver configuration, Docker defaults apply with no rotation or retention guarantees.

**Fix:**
```yaml
logging:
  driver: json-file
  options:
    max-size: "10m"
    max-file: "5"
```

---

#### DK-08 — No Image Signing / Content Trust
**Severity: Low**

No Cosign signing or Docker Content Trust configured despite `cosign.key` being excluded in `.gitignore` (indicating awareness).

**Fix:** Add a Cosign signing step to the CI/CD workflow after image push.

---

#### DK-09 — `scripts/` Directory Not Excluded from `.dockerignore`
**Severity: Low**

**File:** `.dockerignore`

The `scripts/` directory is not excluded. While the Dockerfile uses `COPY src/` (not `COPY .`), adding it proactively prevents future accidental inclusion.

**Fix:** Add `scripts/` to `.dockerignore`.

---

#### DK-10 — No Runtime Security Monitoring (Falco/eBPF)
**Severity: Low**

No Falco or eBPF-based runtime monitoring configured.

**Fix (homelab):** Deploy Falco alongside the service to detect unexpected process spawning or shell access within the container.

---

### Docker Summary

| Severity | Count |
|---|---|
| High | 3 |
| Medium | 2 |
| Low | 5 |

---

## 5. FastAPI Framework Security Audit

### Rules Evaluated (12 total, 3 N/A)

| Rule | Level | CWE | Result |
|---|---|---|---|
| Pydantic request validation | strict | CWE-20 | COMPLIANT |
| Validate path parameters | strict | CWE-22 | COMPLIANT |
| Secure JWT/API key handling | strict | CWE-347 | COMPLIANT |
| Rate limiting | warning | CWE-307 | COMPLIANT (gaps) |
| Resource-level authorization | strict | CWE-862 | COMPLIANT (gaps) |
| ORM / parameterized queries | strict | CWE-89 | COMPLIANT |
| No sensitive data in responses | strict | CWE-200 | COMPLIANT (gaps) |
| Custom exception handlers | warning | CWE-209 | COMPLIANT |
| CORS configuration | strict | CWE-942 | COMPLIANT |
| Secure LLM endpoints | strict | OWASP LLM01 | N/A |
| Secure model loading | strict | OWASP LLM05 | N/A |
| AI-specific rate limiting | strict | OWASP LLM04 | N/A |

### Compliant Areas

- **Pydantic validation** — every endpoint uses Pydantic models with `Field(min_length=..., max_length=..., ge=..., le=...)` on all fields including passwords (complexity validator)
- **Path parameter bounds** — all `user_id`, `mapping_id`, `request_id` use `Path(gt=0, le=2147483647)` throughout
- **API key authentication** — `secrets.token_urlsafe(32)` generation, bcrypt/12-round storage, SHA-256 prefix O(1) lookup, expiry checked
- **Rate limiting** — SlowAPI applied on all endpoints with differentiated limits; `Retry-After` header included in 429 responses
- **Authorization** — `require_user_access()` dependency checks `current_user.id == user_id` or admin scope; DB queries filter by both resource ID AND user_id
- **Response filtering** — `UserResponse` excludes all password/key/session fields; sensitive fields stored as `LargeBinary` (encrypted bytes)
- **Exception handlers** — global handler registered; production mode returns generic message; Pydantic validation errors strip internal file paths
- **CORS** — `validate_cors_origins()` at startup rejects `*`; default origins are specific localhost values

### Findings

#### FA-01 — `/metrics` Endpoint Unauthenticated
**Severity: High** | CWE-862

**File:** `src/api/health.py:159–176`

```python
@router.get("/metrics")
async def metrics() -> Response:
    content, content_type = get_metrics_content()
    return Response(content=content, media_type=content_type)
```

The Prometheus metrics endpoint is fully public. Metrics include `user_id` labels and operational patterns that leak internal user IDs and enable user enumeration.

**Fix:** Require admin API key for `/metrics`, or remove the route and serve metrics exclusively from the internal port 9090 already started in `lifecycle.py:111`.

---

#### FA-02 — `/status` Endpoint Returns Database Error Strings to Unauthenticated Callers
**Severity: Medium** | CWE-200

**File:** `src/api/health.py:250–256`

```python
return {"connected": False, "status": "error", "error": str(e)}
```

Full SQLAlchemy exception text (may include database file paths or connection strings) returned from an unauthenticated endpoint.

**Fix:** Return `"error": "database_unavailable"` to the caller; log `str(e)` internally.

---

#### FA-03 — Approve/Reject Action Endpoints Have No Rate Limiting
**Severity: Medium** | CWE-307

**File:** `src/api/book_create.py:461–492`

`/approve/{request_id}` and `/reject/{request_id}` POST endpoints lack `@limiter.limit()` decorator. While protected by HMAC tokens, no rate limiting prevents token brute-forcing.

**Fix:** Add `@limiter.limit("10/minute")` and inject `request: Request` to both action endpoints.

---

#### FA-04 — `cover_url` Not Validated Against SSRF
**Severity: Medium** | CWE-918

**File:** `src/api/book_create.py:27–37`

```python
cover_url: str | None = Field(default=None, max_length=2048)  # No URL validation
```

The `cover_url` is passed to `client.create_book_from_metadata(cover_url=...)`. The project's `ssrf_protection.py` module exists but is not applied here.

**Fix:**
```python
@field_validator("cover_url")
@classmethod
def validate_cover_url(cls, v: str | None) -> str | None:
    if v is not None:
        from src.utils.ssrf_protection import validate_url, SSRFProtectionError
        try:
            validate_url(v)
        except SSRFProtectionError as e:
            raise ValueError(f"Invalid cover URL: {e}") from e
    return v
```

---

#### FA-05 — Request Size Middleware Trusts `Content-Length` Header Only
**Severity: Medium** | CWE-400

**File:** `src/middleware/request_size_limit.py:59–100`

```python
content_length = request.headers.get("content-length")
if content_length:
    # check size
# Passes through if header absent (chunked transfer encoding bypass)
return await call_next(request)
```

Attackers can omit `Content-Length` (chunked encoding) and stream arbitrarily large bodies.

**Fix:** Stream and count actual body bytes, or use a Starlette `LimitUploadSize` middleware. At minimum, ensure a reverse proxy (nginx/Caddy) enforces body size upstream.

---

#### FA-06 — Pagination Parameters Lack Upper Bounds
**Severity: Low** | CWE-770

**File:** `src/api/mappings.py:36–37`

```python
skip: int = 0,
limit: int = 100,
```

No maximum bound — `limit=9999999` would load an enormous result set.

**Fix:** `skip: int = Query(default=0, ge=0, le=10000)`, `limit: int = Query(default=100, ge=1, le=500)`.

---

#### FA-07 — Approval Tokens Passed as URL Query Parameters
**Severity: Low** | CWE-200

**File:** `src/api/book_create.py:225–240`

Approval tokens appear in URLs (`?token=...`), which are captured in server access logs, browser history, and `Referer` headers.

**Note:** The `Referrer-Policy: strict-origin-when-cross-origin` header in `SecurityHeadersMiddleware` partially mitigates external leakage. Tokens are time-limited. This is an accepted design trade-off for email-based approval flows; document explicitly.

---

#### FA-08 — HTML Template Interpolates Unescaped Values
**Severity: Low** | CWE-79

**File:** `src/api/book_create.py:79–107`

`action` and `request_id` are interpolated into the HTML template without `html.escape()`. While currently safe (values are always literals), the pattern is fragile.

**Fix:** Apply `html.escape()` to all interpolated values regardless of origin.

---

#### FA-09 — OpenAPI Docs Exposed Without Authentication
**Severity: Low** | CWE-862

**File:** `src/app_factory.py:49–57`

`/docs`, `/redoc`, `/openapi.json` are publicly accessible, providing attackers a complete API map.

**Fix:** Disable in production: `docs_url="/docs" if settings.dev_mode else None`.

---

### FastAPI Summary

| Severity | Count |
|---|---|
| High | 1 |
| Medium | 4 |
| Low | 4 |

---

## 6. SQL / Database Security Audit

### Rules Evaluated (8 total)

| Rule | Level | CWE | Result |
|---|---|---|---|
| Parameterized queries | strict | CWE-89 | COMPLIANT |
| Validate dynamic identifiers | strict | CWE-943 | COMPLIANT |
| Implement least privilege | strict | CWE-250, CWE-732 | **VIOLATION** |
| Protect sensitive data | strict | CWE-312, CWE-319 | COMPLIANT |
| Secure stored procedure design | warning | CWE-89, CWE-269 | COMPLIANT (N/A) |
| Limit query results | warning | CWE-770, CWE-400 | **VIOLATION** |
| Prevent UNION-based injection | strict | CWE-89 | COMPLIANT |
| Secure database configuration | strict | CWE-16, CWE-732 | **VIOLATION (partial)** |

### Compliant Areas

- **Parameterized queries** — 100% SQLAlchemy 2.0 ORM; the only raw SQL is `text()` with bound parameters for RLS session variables and `SELECT 1`
- **No dynamic identifiers** — all queries target statically known model classes; no user-controlled table or column names
- **Sensitive data protection** — `abs_password`, `abs_api_key`, `bookwyrm_password` stored as Fernet-encrypted `LargeBinary`; API keys stored as bcrypt hash + SHA-256 prefix; `UserResponse` schema excludes all sensitive fields
- **Key rotation** — `decrypt_data_with_rotation()` supports multiple legacy keys
- **No stored procedures** — all logic in Python application layer
- **No UNION queries** — ORM abstraction makes UNION injection structurally impossible
- **Audit logging** — `AuditLog` table with indexed `user_id`, `action`, `timestamp`, `request_id`; `src/utils/audit_logger.py` covers auth, user CRUD, permission changes

### Findings

#### DB-01 — RLS Policies Reference Wrong Table Name (`sync_state` vs `sync_states`)
**Severity: High** | CWE-250

**File:** `src/database/rls_policies.py:16, 39, 94, 100, 107`

```python
"ALTER TABLE sync_state ENABLE ROW LEVEL SECURITY;",  # BUG: table is sync_states
```

The actual ORM model uses `sync_states` (plural) per `src/database/models.py:131`. The RLS migration silently skips this table in PostgreSQL deployments, leaving `sync_states` with no row-level isolation.

**Fix:** Rename `sync_state` → `sync_states` in all four occurrences across `ENABLE_RLS_STATEMENTS`, `CREATE_POLICY_STATEMENTS`, `DROP_POLICY_STATEMENTS`, and `DISABLE_RLS_STATEMENTS`.

---

#### DB-02 — `book_create_requests` Table Missing from RLS Policies
**Severity: High** | CWE-250

**File:** `src/database/rls_policies.py`

The `book_create_requests` table (added in migration 007, contains approval tokens, status, and payload JSON) is entirely absent from all RLS policy statements. In PostgreSQL deployments, any authenticated database session can read or modify any user's book create requests.

**Fix:** Add to `rls_policies.py`:
```sql
ALTER TABLE book_create_requests ENABLE ROW LEVEL SECURITY;
CREATE POLICY book_create_request_isolation_policy ON book_create_requests
    FOR ALL
    USING (user_id = current_setting('app.current_user_id', true)::integer);
```
Create a migration `008_add_book_create_requests_rls.py` to apply this.

---

#### DB-03 — SQLite Deployments Have No Row-Level Isolation Enforcement
**Severity: Medium** | CWE-250

**File:** `src/database/session.py:168–217`

RLS is PostgreSQL-only. SQLite (the default deployment) relies entirely on application-level `WHERE user_id = ?` filtering. There is no systematic enforcement; if a developer adds an endpoint without a user_id filter, all users' data is exposed.

**Recommendation:** Document this risk explicitly. Consider an ORM-level mixin or base query helper that automatically applies user scoping.

---

#### DB-04 — `list_users` Admin Endpoint Has No Query LIMIT
**Severity: Medium** | CWE-770

**File:** `src/api/users.py:155`

```python
result = await session.execute(select(User).order_by(User.id))
users = result.scalars().all()
```

No `.limit()` applied. Returns all users in one query, potentially causing memory exhaustion in large deployments.

**Fix:** Add pagination: `select(User).order_by(User.id).offset(skip).limit(limit)`.

---

#### DB-05 — Audit Log `details` Field Lacks Sensitive Key Validation
**Severity: Medium** | CWE-312

**File:** `src/utils/audit_logger.py:143–145`

`log_audit_event()` accepts arbitrary `details` dicts. Callers could inadvertently log passwords, tokens, or API keys in audit records (which are stored unencrypted).

**Fix:** Add a denylist check:
```python
FORBIDDEN_DETAIL_KEYS = {"password", "token", "key", "secret", "api_key"}
if details:
    forbidden = set(details.keys()) & FORBIDDEN_DETAIL_KEYS
    if forbidden:
        raise ValueError(f"Forbidden keys in audit details: {forbidden}")
```

---

#### DB-06 — Migration Scripts Use `echo=True` Unconditionally
**Severity: Low** | CWE-532

**Files:** `src/database/migrations/001_add_api_keys.py:36`, `002_add_session_timestamps.py:38`, `005_add_abs_api_key.py:32`

```python
engine = create_async_engine(DATABASE_URL, echo=True)
```

`echo=True` logs all SQL statements, including the `DATABASE_URL` value (which may contain PostgreSQL credentials) to stdout during migration runs.

**Fix:** `echo = os.getenv("DATABASE_ECHO", "false").lower() == "true"` (matches pattern in `database/session.py:47`).

---

#### DB-07 — `get_unmatched_books()` Fetches All Mappings Without Pagination
**Severity: Low** | CWE-770

**File:** `src/services/unmatched_books.py:49–52`

```python
result = await self.db_session.execute(
    select(BookMapping).where(BookMapping.user_id == user_id)
)
mappings = result.scalars().all()  # No LIMIT
```

A user with thousands of mappings would cause a large memory allocation.

**Fix:** Process in batches (e.g., 1000 records at a time) or document expected upper bound.

---

#### DB-08 — Mapping `limit` Parameter Has No Maximum Cap
**Severity: Low** | CWE-770

**File:** `src/api/mappings.py:37`

`limit: int = 100` has no `le=` upper bound constraint. Callers can pass `limit=9999999`.

**Fix:** `limit: int = Query(default=100, ge=1, le=500)`.

---

### SQL/Database Summary

| Severity | Count |
|---|---|
| High | 2 |
| Medium | 3 |
| Low | 3 |

---

## 7. Core & CI/CD Infrastructure Security Audit

### Rules Evaluated

Rule files: `rules/_core/owasp-2025.md`, `rules/_core/agent-security.md`, `rules/cicd/_core/cicd-security.md`, `rules/cicd/github-actions/CLAUDE.md`

### Compliant Areas

- **Secret management** — `.gitignore` excludes `.env*`, `cosign.key`, `*.sig`, `*.db`; `ENCRYPTION_KEY` loaded via Pydantic `BaseSettings`; placeholder key rejected at startup
- **Cryptography** — bcrypt 12 rounds, Fernet AES-128-CBC/HMAC-SHA256, `hmac.compare_digest()` for timing-safe comparison, `secrets` module for all CSPRNG
- **Input validation** — all settings fields typed with bounds; CORS wildcard rejected at startup
- **SSRF** — DNS resolution validates resolved IPs; cloud metadata endpoints blocked; SSRF counter in Prometheus
- **Security headers** — full middleware: X-Frame-Options, X-Content-Type-Options, HSTS, CSP, Referrer-Policy, Permissions-Policy
- **Rate limiting** — SlowAPI with per-user/per-key/per-IP priority; 5/hr for registration; alert rate limiting (sliding window)
- **Authentication** — SHA-256 prefix O(1) lookup, bcrypt verification, expiry enforcement, scope-based authorization
- **Audit logging** — database-backed audit log with IP, user agent, request ID, indexed timestamps
- **Log sanitization** — `log_sanitizer.py` strips passwords, tokens, API keys, JWTs, PEM keys, Authorization headers
- **Dependency scanning** — `pip-audit`, `bandit`, `detect-secrets`, `pre-commit` all in dev requirements
- **Version pinning** — production dependencies pinned to specific versions (one exception: `fastapi>=0.116.0`)

### Findings

#### CI-01 — GitHub Actions NOT Pinned by Full SHA (Supply Chain Risk)
**Severity: Critical** | OWASP A03:2025

**Files:** `.github/workflows/security-scan.yml`, `.github/workflows/update-images.yml`

```yaml
- uses: actions/checkout@v4                    # Mutable tag
- uses: aquasecurity/trivy-action@master       # Floating branch — CRITICAL
- uses: github/codeql-action/upload-sarif@v3   # Mutable tag
- uses: actions/setup-python@v5
- uses: peter-evans/create-pull-request@v6
```

`aquasecurity/trivy-action@master` is a live branch pointer — malicious code pushed to that branch executes in every pipeline run. Mutable tags (`@v4`, `@v3`, etc.) can be moved by the action maintainer.

**Fix:** Pin every action by full commit SHA:
```yaml
- uses: actions/checkout@b4ffde65f46336ab88eb53be808477a3936bae11  # v4.1.1
- uses: aquasecurity/trivy-action@d43c1f16c00cfd3978dde6c07f4bbcf9eb6993ca  # v0.28.0
```

---

#### CI-02 — No Explicit `permissions:` Block in Workflows
**Severity: High**

**Files:** Both workflow files

Without `permissions: {}` at the workflow level, `GITHUB_TOKEN` defaults to broad repository permissions. A compromised workflow step could modify code, create releases, or read secrets.

**Fix:**
```yaml
permissions: {}  # Deny all by default

jobs:
  job-name:
    permissions:
      contents: read
      security-events: write  # Only what the job needs
```

---

#### CI-03 — Security Scan Workflow Does Not Fail Pipeline on Vulnerability Findings
**Severity: High**

**File:** `.github/workflows/security-scan.yml`

Both Trivy (`exit-code` missing) and pip-audit (`--format json --output ...` saves results but doesn't fail) always exit 0. The security scan is purely informational — vulnerable code can be merged and deployed.

**Fix:** Add `exit-code: '1'` to Trivy. Remove `--format json --output` from pip-audit when pipeline enforcement is desired.

---

#### CI-04 — Dependency Versions Inconsistent Between `pyproject.toml` and `requirements.txt`
**Severity: High**

| Package | `pyproject.toml` | `requirements.txt` |
|---|---|---|
| `cryptography` | `==41.0.7` (has known CVEs) | `==46.0.5` |
| `fastapi` | `==0.104.1` | `>=0.116.0` (unpinned) |
| `uvicorn` | `==0.24.0` | `==0.30.0` |
| `sqlalchemy` | `==2.0.23` | `==2.0.36` |

`pip install -e .` using `pyproject.toml` installs `cryptography==41.0.7` which has known CVEs fixed in later versions. `fastapi>=0.116.0` in `requirements.txt` is an unpinned range.

**Fix:** Synchronize all versions. Pin `fastapi` to an exact version. Treat `requirements.txt` as canonical.

---

#### CI-05 — No Hash-Based Dependency Verification (`--require-hashes`)
**Severity: High**

**Files:** `requirements.txt`, `requirements-dev.txt`

No `--hash=sha256:` entries in either requirements file. A tampered package matching the version specifier would be installed silently.

**Fix:** Generate with `pip-compile --generate-hashes requirements.in -o requirements.txt`.

---

#### CI-06 — No SBOM Generation or Artifact Signing
**Severity: Medium**

No Software Bill of Materials (SBOM) or Cosign/SLSA provenance attestation in any workflow despite `cosign.key` being excluded in `.gitignore`.

**Fix:** Add `anchore/sbom-action` and `actions/attest-build-provenance` steps to the build workflow.

---

#### CI-07 — No GitHub Environment Protection Rules
**Severity: Medium**

Neither workflow uses `environment:` with required reviewers, deployment approval gates, or branch restrictions.

**Fix:** Configure a `production` GitHub environment with required reviewer approval before deployment.

---

#### CI-08 — `update-images.yml` Runs Shell Script Without Integrity Check
**Severity: Medium**

**File:** `.github/workflows/update-images.yml:21–23`

```yaml
- run: chmod +x scripts/update-base-images.sh && ./scripts/update-base-images.sh
```

Script is executed without hash verification. If the workflow were reachable from a fork PR (`pull_request_target`), it would execute attacker-controlled scripts.

**Fix:** Confirm the workflow only triggers on `schedule` and `workflow_dispatch`. Add branch restriction to `main` only.

---

#### CI-09 — Rate Limiter Uses In-Memory Storage (Per-Process)
**Severity: Low**

**File:** `src/middleware/rate_limit.py:69`

```python
storage_uri="memory://",  # Per-process only
```

In multi-worker deployments, limits are per-process. Attackers can multiply their effective rate limit by the worker count.

**Fix:** Configure Redis: `storage_uri=f"redis://{REDIS_HOST}:{REDIS_PORT}"`.

---

#### CI-10 — CSP Allows `'unsafe-inline'` for Styles
**Severity: Low**

**File:** `src/middleware/security_headers.py:171–179`

```python
"style-src 'self' 'unsafe-inline'; "  # Required for FastAPI Swagger UI
```

Allows CSS injection attacks. Acknowledged in the code as a Swagger UI compatibility requirement.

**Fix:** Use nonce-based CSP for style tags on docs paths, or disable Swagger in production (see FA-09).

---

#### CI-11 — Auth Middleware Does Not Log Client IP / User Agent for Failed Auth
**Severity: Medium**

**File:** `src/auth/middleware.py:100–126`

Failed API key authentication logs a warning but does not capture client IP or user agent. The `audit_logger.py` infrastructure supports these fields but they are not passed.

**Fix:**
```python
ip = request.client.host if request.client else None
ua = request.headers.get("user-agent")
await log_authentication_attempt(db, username="api_key", success=False,
                                  ip_address=ip, user_agent=ua)
```

---

#### CI-12 — No `.github/CODEOWNERS` for Workflow File Protection
**Severity: Low**

Any user with write access can modify pipeline YAML files without a designated reviewer.

**Fix:**
```
# .github/CODEOWNERS
.github/workflows/ @twebb
scripts/ @twebb
```

---

#### CI-13 — No Disaster Recovery Documentation for Pipelines
**Severity: Low**

No documented recovery procedure for CI/CD pipeline failure or corruption.

**Fix:** Add a `docs/operations/cicd-recovery.md` with restore procedures.

---

#### CI-14 — `pyproject.toml` Contains Placeholder Email
**Severity: Low**

**File:** `pyproject.toml:14`

```toml
{name = "twebb", email = "twebb@example.com"}
```

Placeholder email. Low impact for a private deployment but should be corrected before any public release.

---

### Core / CI-CD Summary

| Severity | Count |
|---|---|
| Critical | 1 |
| High | 4 |
| Medium | 4 |
| Low | 5 |

---

## 8. Master Findings Table

| ID | Domain | Severity | CWE | Title | File(s) |
|---|---|---|---|---|---|
| CI-01 | CI/CD | **Critical** | CWE-1395 | Actions not pinned by SHA; `@master` floating branch | `.github/workflows/*.yml` |
| DK-01 | Docker | **High** | — | Read-only filesystem disabled (commented out) | `docker-compose.yml:42` |
| DK-02 | Docker | **High** | — | `seccomp:unconfined` disables all syscall filtering | `docker-compose.yml:30` |
| DK-03 | Docker | **High** | CWE-250 | Unnecessary capabilities re-added after `cap_drop: ALL` | `docker-compose.yml:35–39` |
| PY-04 | Python | **High** | CWE-916 | User passwords use reversible encryption (architectural) | `src/database/encryption.py` |
| DB-01 | SQL | **High** | CWE-250 | RLS table name typo: `sync_state` should be `sync_states` | `src/database/rls_policies.py` |
| DB-02 | SQL | **High** | CWE-250 | `book_create_requests` table missing from RLS policies | `src/database/rls_policies.py` |
| FA-01 | FastAPI | **High** | CWE-862 | `/metrics` endpoint unauthenticated, leaks user IDs | `src/api/health.py:159–176` |
| CI-02 | CI/CD | **High** | — | No `permissions:` block in workflows (broad GITHUB_TOKEN) | `.github/workflows/*.yml` |
| CI-03 | CI/CD | **High** | — | Security scan never fails pipeline on vulnerability findings | `.github/workflows/security-scan.yml` |
| CI-04 | CI/CD | **High** | CWE-1395 | `pyproject.toml` / `requirements.txt` version mismatch; old `cryptography` with CVEs | Both files |
| CI-05 | CI/CD | **High** | CWE-1395 | No `--require-hashes` dependency verification | `requirements.txt` |
| DK-04 | Docker | **Medium** | — | Trivy scan missing `exit-code: '1'` | `.github/workflows/security-scan.yml` |
| DK-05 | Docker | **Medium** | — | `python:3.11-slim` base has shell; `appuser` shell is `/bin/bash` | `Dockerfile:28, 56` |
| FA-02 | FastAPI | **Medium** | CWE-200 | `/status` returns `str(e)` database error to unauthenticated callers | `src/api/health.py:250–256` |
| FA-03 | FastAPI | **Medium** | CWE-307 | Approve/reject endpoints have no rate limiting | `src/api/book_create.py:461–492` |
| FA-04 | FastAPI | **Medium** | CWE-918 | `cover_url` not validated against SSRF | `src/api/book_create.py:27–37` |
| FA-05 | FastAPI | **Medium** | CWE-400 | Request size middleware trusts `Content-Length` header only | `src/middleware/request_size_limit.py` |
| PY-01 | Python | **Medium** | CWE-377 | Insecure temp file: `delete=False`, predictable name, contains CSRF data | `src/bookwyrm/client.py:667–675` |
| PY-02 | Python | **Medium** | CWE-209 | Dev mode returns raw exception messages in HTTP response | `src/utils/error_formatter.py:74–76` |
| DB-03 | SQL | **Medium** | CWE-250 | SQLite has no row-level isolation enforcement layer | `src/database/session.py` |
| DB-04 | SQL | **Medium** | CWE-770 | `list_users` admin endpoint has no LIMIT | `src/api/users.py:155` |
| DB-05 | SQL | **Medium** | CWE-312 | Audit log `details` field lacks sensitive key validation | `src/utils/audit_logger.py` |
| CI-06 | CI/CD | **Medium** | — | No SBOM generation or artifact signing | Workflows |
| CI-07 | CI/CD | **Medium** | — | No GitHub environment protection rules | Workflows |
| CI-08 | CI/CD | **Medium** | — | `update-images.yml` runs shell script without integrity check | `.github/workflows/update-images.yml` |
| CI-11 | CI/CD | **Medium** | CWE-778 | Auth middleware doesn't log client IP/UA for failed auth | `src/auth/middleware.py` |
| DK-06 | Docker | **Low** | — | Duplicate `curl` installation in Dockerfile | `Dockerfile:31, 33–53` |
| DK-07 | Docker | **Low** | — | No logging driver / rotation configured | `docker-compose.yml` |
| DK-08 | Docker | **Low** | — | No image signing / content trust | CI workflows |
| DK-09 | Docker | **Low** | — | `scripts/` not in `.dockerignore` | `.dockerignore` |
| DK-10 | Docker | **Low** | — | No runtime security monitoring (Falco) | Infrastructure |
| FA-06 | FastAPI | **Low** | CWE-770 | Pagination `limit` has no upper bound | `src/api/mappings.py:36–37` |
| FA-07 | FastAPI | **Low** | CWE-200 | Approval tokens in URL query parameters (logged in access logs) | `src/api/book_create.py:225–240` |
| FA-08 | FastAPI | **Low** | CWE-79 | HTML template interpolates unescaped values | `src/api/book_create.py:79–107` |
| FA-09 | FastAPI | **Low** | CWE-862 | OpenAPI docs exposed without authentication | `src/app_factory.py:49–57` |
| PY-03 | Python | **Low** | CWE-209 | Health endpoints return `str(e)` to unauthenticated callers | `src/api/health.py` |
| PY-05 | Python | **Low** | CWE-918 | Playwright URL not pre-validated against SSRF | `src/bookwyrm/anubis_playwright.py` |
| PY-06 | Python | **Low** | CWE-209 | `traceback.format_exc()` in lifecycle logs | `src/lifecycle.py:104, 114, 138` |
| PY-07 | Python | **Low** | CWE-209 | `str(e)` redundant in log format string with `exc_info=True` | `src/app_factory.py:186–190` |
| PY-08 | Python | **Low** | CWE-209 | Temp file full path logged (filesystem layout disclosure) | `src/bookwyrm/client.py:672–675` |
| PY-09 | Python | **Low** | CWE-200 | `/status` and `/health/ready` entirely unauthenticated | `src/api/health.py` |
| DB-06 | SQL | **Low** | CWE-532 | Migration scripts use `echo=True`, may log DB credentials | `src/database/migrations/001-005` |
| DB-07 | SQL | **Low** | CWE-770 | `get_unmatched_books()` fetches all mappings without pagination | `src/services/unmatched_books.py:49` |
| DB-08 | SQL | **Low** | CWE-770 | Mapping `limit` parameter has no maximum cap | `src/api/mappings.py:37` |
| CI-09 | CI/CD | **Low** | — | Rate limiter uses in-memory storage (per-process only) | `src/middleware/rate_limit.py:69` |
| CI-10 | CI/CD | **Low** | — | CSP allows `'unsafe-inline'` for styles | `src/middleware/security_headers.py` |
| CI-12 | CI/CD | **Low** | — | No CODEOWNERS for workflow file protection | — |
| CI-13 | CI/CD | **Low** | — | No disaster recovery documentation for pipelines | — |
| CI-14 | CI/CD | **Low** | — | `pyproject.toml` contains placeholder email | `pyproject.toml:14` |

**Total: 51 findings** — 1 Critical, 9 High, 17 Medium, 24 Low

---

## 9. Remediation Priority Roadmap

### Phase 1 — Fix Now (Critical / High) — Estimated: 1–2 days

| ID | Action | Effort |
|---|---|---|
| **CI-01** | Pin all GitHub Actions to full commit SHAs; replace `@master` on trivy-action immediately | 1 hr |
| **DK-01** | Uncomment `read_only: true` in `docker-compose.yml` | 5 min |
| **DK-02** | Remove `seccomp:unconfined` line from `docker-compose.yml` | 5 min |
| **DK-03** | Remove all `cap_add` entries from `docker-compose.yml` | 5 min |
| **DB-01** | Rename `sync_state` → `sync_states` in `rls_policies.py` (4 locations) | 15 min |
| **DB-02** | Add `book_create_requests` to RLS policies + create migration 008 | 1 hr |
| **FA-01** | Add authentication to `/metrics` endpoint or remove route (use internal port 9090) | 30 min |
| **CI-02** | Add `permissions: {}` blocks to both workflow files | 30 min |
| **CI-03** | Add `exit-code: '1'` to Trivy; fix pip-audit step | 15 min |
| **CI-04** | Synchronize `pyproject.toml` and `requirements.txt` versions; pin `fastapi` | 1 hr |
| **DK-05** | Change `appuser` shell from `/bin/bash` to `/sbin/nologin` | 5 min |

### Phase 2 — Fix Soon (Medium) — Estimated: 1–3 days

| ID | Action | Effort |
|---|---|---|
| **CI-05** | Generate hash-pinned requirements with `pip-compile --generate-hashes` | 2 hrs |
| **FA-04** | Add `cover_url` SSRF validation using existing `ssrf_protection.py` | 30 min |
| **FA-03** | Add `@limiter.limit("10/minute")` to approve/reject endpoints | 15 min |
| **FA-02** | Replace `str(e)` with generic message in `/status` error response | 15 min |
| **FA-05** | Enforce actual body size limit (not just Content-Length header) | 2 hrs |
| **DB-04** | Add `.offset(skip).limit(limit)` to `list_users` query | 15 min |
| **DB-05** | Add sensitive key denylist to `log_audit_event()` | 30 min |
| **CI-11** | Log client IP and user agent for failed authentication attempts | 30 min |
| **PY-01** | Remove/fix debug temp file in `bookwyrm/client.py` | 30 min |
| **PY-02** | Add startup warning log when `DEV_MODE=true` | 15 min |
| **DB-03** | Document SQLite isolation risk; consider ORM base mixin for user scoping | 2 hrs |
| **CI-06** | Add SBOM generation step to build workflow | 1 hr |
| **CI-07** | Configure GitHub environment protection rules | 30 min |
| **CI-08** | Restrict `update-images.yml` to `main` branch only | 15 min |

### Phase 3 — Scheduled Cleanup (Low) — Estimated: 1–2 days

| ID | Action |
|---|---|
| **DB-06** | Fix `echo=True` in migration scripts |
| **FA-06** | Add `le=500` bound to pagination `limit` parameter |
| **DB-07** | Add pagination to `get_unmatched_books()` |
| **DB-08** | Add `Query(ge=1, le=500)` to mapping list endpoint |
| **PY-05** | Add URL validation before `page.goto()` in Playwright helper |
| **PY-06** | Replace `traceback.format_exc()` with `exc_info=True` in lifecycle.py |
| **PY-07** | Remove redundant `str(e)` from log format string |
| **FA-08** | Apply `html.escape()` to all interpolated HTML template values |
| **FA-09** | Disable OpenAPI docs in production (`docs_url=None`) |
| **DK-06** | Consolidate duplicate `curl` apt-get install in Dockerfile |
| **DK-07** | Add logging driver config to docker-compose.yml |
| **CI-10** | Evaluate nonce-based CSP or disable docs to remove `'unsafe-inline'` |
| **CI-12** | Create `.github/CODEOWNERS` |
| **DK-08** | Implement Cosign image signing in build workflow |
| **CI-09** | Configure Redis-backed rate limiter for multi-worker deployments |
| **PY-04** | Document reversible encryption architecture and add SECURITY.md |
| **CI-14** | Update placeholder email in `pyproject.toml` |

---

## 10. Strengths Summary

Despite 51 findings, the overall quality of this codebase's security implementation is high. These strengths were consistently noted across all five auditors:

| Area | Implementation |
|---|---|
| **Cryptography** | bcrypt/12 rounds for API keys; Fernet AES-128-CBC for credentials at rest; `hmac.compare_digest()` for timing-safe comparison; `secrets` module exclusively for CSPRNG |
| **SQL injection prevention** | 100% SQLAlchemy 2.0 ORM; no string-concatenated SQL found anywhere; `text()` only used with bound parameters |
| **SSRF protection** | Comprehensive `ssrf_protection.py` with private IP blocking, cloud metadata endpoint blocking, and DNS resolution verification; wired into all URL configuration fields |
| **Input validation** | Pydantic models with explicit bounds on every API endpoint; password complexity enforcement; CORS wildcard rejected at startup by validator |
| **Authorization** | Resource-level `require_user_access()` dependency; DB queries double-filtered by user_id and resource ID; scope-based API access; admin scope required for admin operations |
| **Secrets management** | `.env` excluded; `ENCRYPTION_KEY` validated at startup; placeholder key rejected; key rotation supported via `LEGACY_ENCRYPTION_KEYS` |
| **Security headers** | Full middleware: HSTS, CSP, X-Frame-Options, X-Content-Type-Options, X-XSS-Protection, Referrer-Policy, Permissions-Policy |
| **Audit logging** | Database-backed audit log with IP, user agent, request ID, indexed timestamps; covers auth, user CRUD, permission changes |
| **Log sanitization** | `log_sanitizer.py` strips passwords, API keys, JWTs, PEM keys, Authorization headers from log output |
| **Error handling** | Production: generic messages only; validation errors strip internal file paths; dev mode gated behind `DEV_MODE` env var |
| **Rate limiting** | SlowAPI on all endpoints with differentiated limits; alert rate limiting (sliding window 10/hr); `Retry-After` header on 429 responses |
| **Docker baseline** | Multi-stage build; SHA256 pinning with automated weekly updates; non-root user; health checks; resource limits; `cap_drop: ALL`; `no-new-privileges` |
| **CI/CD baseline** | Trivy vulnerability scanning; pip-audit dependency scanning; bandit static analysis; detect-secrets; pre-commit hooks |

---

*Report generated by 5 parallel security audit sub-agents on 2026-02-19.*
*Rule source: `/mnt/c/Users/Tom Webb/code/claude-secure-coding-rules`*

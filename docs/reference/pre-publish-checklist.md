# Pre-GitHub-Publish Checklist

A comprehensive checklist before making a repository public. Security is the most critical section, but all sections matter — especially if AI tools were used in development.

> **Vibe coding stat:** ~45–47% of AI-generated code contains security vulnerabilities. Every line needs human review before publishing.

---

## 0. Starting point: go private first

- [ ] Create the repository as **private** and only flip to public after completing this checklist
- [ ] Audit every branch, not just `main` — feature branches are visible too

---

## 1. Secrets & Credentials (Critical)

The most common and most damaging pre-publish failure. Secrets committed even once live in git history forever.

- [ ] `.env` and all credential files are in `.gitignore` **before the first commit** (not after)
- [ ] No API keys, tokens, passwords, or connection strings hardcoded anywhere in source files
- [ ] Scan the **entire git history** (not just current files):
  ```bash
  trufflehog git file://.
  # or
  gitleaks detect
  # or (already configured in this project)
  detect-secrets scan
  ```
- [ ] Commit messages contain no credentials, internal hostnames, or sensitive context
- [ ] CI/CD secrets stored in GitHub Secrets, not in workflow YAML files
- [ ] Frontend code does not contain API keys — all external API calls go through backend proxy
- [ ] If any secret was ever committed (even in an old branch): **treat it as compromised, rotate it immediately** before going public
- [ ] GitHub Push Protection enabled on the repo settings
- [ ] GitHub Secret Scanning enabled

---

## 2. AI-Generated Code Specific (Vibe Coding)

Do not skip this section if AI tools were used. "It seems to work" is not enough.

- [x] You can explain what every significant function does — not just that it runs
- [x] Authentication logic is enforced **server-side**, not just client-side
- [x] Role/permission checks originate from the server, not from client-submitted values
- [x] All database queries use parameterized statements, not string interpolation
- [x] No custom cryptography — AI invents crypto that looks plausible but is broken. Use established libraries (bcrypt, cryptography, NaCl)
- [x] Auth was not built from scratch — using an established library or service (e.g., Auth0, Firebase Auth) or a well-reviewed implementation
- [x] All dependencies the AI introduced have been reviewed (AI adds libraries without flagging them)
- [x] Input validation exists **server-side** — client-side only validation is not validation
- [x] File upload handlers: validate content type (not just extension), enforce size limits, restrict formats — **N/A: no file upload endpoints**
- [x] No wildcard CORS (`Access-Control-Allow-Origin: *`) on endpoints with sensitive data
- [x] Rate limiting exists on public-facing API endpoints
- [x] No `console.log` / `print` statements leaking sensitive data in production paths
- [x] Infrastructure-as-code (Terraform, Docker, K8s) reviewed for public exposure and least-privilege

---

## 3. Dependencies & Supply Chain

- [x] Every third-party package added (especially by AI) has been reviewed — check adoption, maintenance activity, and last release date
- [x] Lockfile committed (`requirements.txt` pinned, `poetry.lock`, `package-lock.json`)
- [x] Dependencies scanned for known CVEs:
  ```bash
  # Python
  safety check
  pip-audit
  # or
  trivy fs .
  ```
- [x] Dependencies checked for End-of-Life (EOL) status
- [x] No obviously abandoned packages (last release > 2 years, no response to issues)
- [x] Dependabot enabled in GitHub repository settings

---

## 4. Code Quality

This is where you separate "it works" from "it's good."

- [x] All tests pass: `pytest`
- [x] Linting clean: `black src/ tests/ && mypy src/ && flake8 src/ tests/`
- [x] Vulture (dead code): `vulture src/ .vulture_whitelist.py --min-confidence 80`
- [ ] No file over 450 lines (per project standard) — 8 files over limit; deferred, not blocking publish
- [ ] No function over 50 lines (per project standard) — 96 violations; deferred, not blocking publish
- [x] No dead code — functions, imports, variables that are never used
- [x] Error messages shown to users are generic; detailed errors are logged server-side only
- [x] No commented-out blocks of code left in — if it's dead, delete it
- [x] No debug endpoints (e.g., `/debug`, `/admin` with no auth) left enabled — `auth/examples.py` has admin routes but is not registered in the app
- [x] HTTPS enforced for all web-facing endpoints — `bookwyrm_use_http` flag exists for self-hosted installs only; security headers middleware enforces HTTPS in production
- [x] Consistent naming conventions throughout (no mix of camelCase and snake_case in Python)

---

## 5. "Not AI Slop" — Proof of Craft

These are the signals that distinguish a thoughtfully built project from a throwaway AI dump.

- [x] **Commits tell a story** — the git log shows a coherent development narrative, not just "fix", "fix", "fix", "update", "final", "final2"
- [x] **Commit messages are specific** — "fix auth token refresh race condition" not "fix bug"
- [x] **No placeholder content** — no Lorem ipsum, no `# TODO: add real logic here`, no `pass` where real implementation belongs
- [x] **Consistent voice in docs** — README doesn't switch between passive AI-speak ("It should be noted that...") and direct language
- [x] **README has a clear, specific value proposition** — not "this project does X and Y and also Z" but a single clear sentence about what this solves and for whom
- [x] **README includes a real usage example** that you've actually run — not a hypothetical snippet
- [x] **Error handling is intentional** — specific exception types caught, not bare `except:` or catch-all handlers that swallow errors silently
- [x] **Variable and function names are meaningful** — no `data`, `result`, `temp`, `obj` as final names
- [x] **No structural inconsistency** — modules follow the same patterns throughout; AI often generates each file in a subtly different style
- [x] **The project has a clear scope** — it doesn't try to do everything. If you can't explain what it *doesn't* do, that's a red flag
- [x] **You've used it yourself** — run the full user flow end-to-end before publishing
- [x] **No hallucinated imports or references** — every import resolves, every referenced file/function exists

---

## 6. Git History & Repository Hygiene

- [x] Review `git log --oneline` for anything that looks like a secret dump or accident
- [x] Reviewed all commits since the beginning for accidentally committed files (`git log --diff-filter=A --name-only`)
- [x] Used `git add <specific files>` not `git add -A` or `git add .` during sensitive commits
- [x] If secrets were in history and need purging: use `git filter-repo` (not `git rm`, which leaves history intact) — N/A, no secrets found
- [x] All GitHub Actions workflows (`.github/workflows/`) reviewed:
  - No hardcoded credentials in YAML
  - Only trusted, pinned Actions used (not `uses: some-action@latest`)
  - Permissions scoped to minimum needed

---

## 7. Documentation

- [x] **README.md** exists with: what the project does, who it's for, installation steps, basic usage, and build/test commands
- [x] README does not reference internal infrastructure, internal URLs, or internal system names
- [x] README does not contain internal architecture decisions that were meant to be private
- [x] **LICENSE** file present with an appropriate license
- [x] `CONTRIBUTING.md` present if you want contributions — N/A, personal project
- [x] `.gitignore` appropriate for Python/FastAPI project
- [x] Any TODO/FIXME comments that reference security workarounds, known vulnerabilities, or internal context have been removed or resolved
- [x] `TROUBLESHOOT.md` does not contain sensitive internal details — internal file is gitignored; public TROUBLESHOOTING.md is clean

---

## 8. GitHub Repository Settings

- [x] Branch protection on `main`: require PR review, require passing CI, no direct push, no force push
- [x] 2FA enabled for your account (and all collaborators if any)
- [x] Dependabot enabled (Security → Dependabot alerts)
- [x] Secret scanning enabled
- [x] Code scanning / CodeQL enabled if applicable — N/A, Semgrep + Bandit cover this
- [x] Repository description and topics filled in (makes it discoverable and signals it's maintained)
- [x] Social preview image set if you care about shareability — N/A, personal project

---

## 9. Pre-Publish Final Checks

Run these immediately before flipping visibility to public:

```bash
# 1. Full secrets scan
trufflehog git file://.

# 2. Full test + lint suite
source venv/bin/activate
black src/ tests/ && mypy src/ && flake8 src/ tests/ && vulture src/ .vulture_whitelist.py --min-confidence 80 && pytest

# 3. Dependency vulnerability scan
pip-audit

# 4. Check what's actually in git
git log --oneline | head -20
git diff HEAD~5 HEAD --name-only

# 5. Verify .gitignore is working
git status  # .env should NOT appear here
```

- [x] All of the above passed cleanly
- [x] Reviewed the repository as an **outsider** — click through every file on GitHub's web UI before making public
- [x] Asked: "Would I be embarrassed if a senior engineer reviewed this?" — No

---

## Tools Reference

| Purpose | Tool |
|---|---|
| Secrets scanning | `trufflehog`, `gitleaks`, `detect-secrets` |
| Python SAST | `bandit`, `semgrep` |
| Dependency CVEs | `pip-audit`, `safety`, `trivy` |
| Dead code | `vulture` |
| Formatting | `black`, `isort` |
| Type checking | `mypy` |
| Linting | `flake8` |
| License scanning | `pip-licenses`, `scancode-toolkit` |

---

*Sources: Aikido Security, Cloud Security Alliance, Evil Martians, Beagle Security, Wiz, GitHub Docs, amilajack/project-checklist, BlakYaks, TruffleHog, Kaspersky research*

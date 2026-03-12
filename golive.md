# Go-Live Checklist (Public Repo Readiness)

Use this checklist before switching the repository to public visibility.

## 1) Blockers: Secrets & Credentials (Do First)

- [ ] Revoke and rotate any real tokens/passwords that were committed.
- [ ] Remove hardcoded secrets from tracked files and replace with environment variables/placeholders.
- [ ] Confirm these known files are sanitized:
  - [ ] `tests/manual/test_abs_connection.py`
  - [ ] `tests/local_test_config.sh`
  - [ ] `scripts/test_poc_sync.sh`
  - [ ] `scripts/quick_poc_test.sh`
  - [ ] `tests/manual/test_bookwyrm_connection.py`
  - [ ] Other files under `tests/manual/` containing hardcoded password values
- [ ] Re-scan repository for leaked secrets after sanitization.
- [ ] Evaluate whether git history rewrite is required (if real secrets were exposed).
- [ ] If history rewrite is performed, force-push safely and notify collaborators to re-clone.

## 2) Secret Scanning Hardening

- [ ] Tighten `.gitleaks.toml` allowlist patterns so test/script directories are not broadly ignored.
- [ ] Keep only minimal, explicit allowlist entries for known false positives.
- [ ] Run local secret scans:
  - [ ] `gitleaks detect --source .`
  - [ ] `pre-commit run detect-secrets --all-files`
- [ ] Ensure CI secret scanning blocks leaks on PRs.

## 3) Legal & Metadata

- [ ] Add `LICENSE` file (README currently references MIT license file).
- [ ] Confirm license text and copyright year/owner are correct.
- [ ] Update repository URLs from private/internal host to public URL:
  - [ ] `README.md`
  - [ ] `pyproject.toml`
  - [ ] Any docs/scripts referencing private LAN git URL
- [ ] Verify author contact email is appropriate for public visibility.

## 4) Documentation for Public Users

- [ ] Validate `README.md` quick start works from clean environment.
- [ ] Ensure `.env.example` contains placeholders only (no secrets).
- [ ] Add or finalize:
  - [ ] `CONTRIBUTING.md`
  - [ ] `CODE_OF_CONDUCT.md`
  - [ ] `SUPPORT.md` (optional but recommended)
  - [ ] `CHANGELOG.md` (recommended)
- [ ] Add issue/PR templates under `.github/` (recommended).

## 5) Repository Hygiene

- [ ] Review uncommitted changes; commit only intended files.
- [ ] Ensure generated/local artifacts are not tracked:
  - [ ] `venv/`
  - [ ] `htmlcov/`
  - [ ] `logs/`
  - [ ] local DB/data artifacts
- [ ] Verify `.gitignore` and `.dockerignore` exclude sensitive/local files correctly.
- [ ] Confirm no personal/internal-only docs are being published unintentionally.

## 6) Quality & Security Validation

- [ ] Run full test suite:
  - [ ] `pytest`
- [ ] Run lint/type/security checks:
  - [ ] `black src/ tests/`
  - [ ] `mypy src/`
  - [ ] `flake8 src/ tests/`
  - [ ] `vulture src/ .vulture_whitelist.py --min-confidence 80`
  - [ ] `pre-commit run --all-files`
- [ ] Run dependency and SAST scans:
  - [ ] `pip-audit -r requirements.txt -r requirements-dev.txt`
  - [ ] `bandit -r src/`
  - [ ] `semgrep scan --config auto`
- [ ] Resolve or document accepted risks with rationale.

## 7) CI/CD & Branch Protections

- [ ] Enable branch protection for `main`:
  - [ ] Require PR reviews
  - [ ] Require status checks
  - [ ] Block force pushes/deletions
- [ ] Enable GitHub security features:
  - [ ] Secret scanning
  - [ ] Push protection
  - [ ] Dependabot alerts
  - [ ] Dependabot security updates
- [ ] Verify required workflows pass on a fresh PR.

## 8) Release Preparation

- [ ] Create a release tag and notes (e.g., `v1.0.0`).
- [ ] Include breaking changes, migration notes, and known limitations.
- [ ] Confirm install/run commands in docs match released code.
- [ ] Announce security reporting process (`SECURITY.md` contact path).

## 9) Final Pre-Public Gate

- [ ] Independent final secret scan on HEAD and history.
- [ ] Spot-check top docs/pages from perspective of a first-time user.
- [ ] Confirm no internal IPs/hosts remain where public URLs are expected.
- [ ] Confirm repository visibility switch owner/admin is ready.
- [ ] Switch repo to public.

---

## Quick Verification Commands

```bash
git status --short
git ls-files | wc -l
pre-commit run --all-files
pytest
gitleaks detect --source .
pip-audit -r requirements.txt -r requirements-dev.txt
```

---

## Rollback Plan (If Something Leaks Post-Public)

1. Immediately rotate leaked credentials.
2. Revoke compromised tokens/keys at provider.
3. Remove secret from code and rewrite history if required.
4. Force-push rewritten history and notify all collaborators.
5. Re-run secret scans and document incident response in `TROUBLESHOOT.md`.

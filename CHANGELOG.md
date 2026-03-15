# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-03-15

### Added
- Real-time audiobook progress sync from Audiobookshelf to BookWyrm via REST polling
- Multi-user support with per-user encrypted credentials (Fernet/AES-128)
- Book matching by ISBN, ASIN, and manual mapping fallback
- ABS Quick Match fallback using title + author combined search
- Book creation approval workflow with ntfy push notifications
- Webhook support for external integrations
- Prometheus metrics endpoint (`/metrics`)
- Dashboard API for sync status overview
- Bulk import tool for backfilling existing finished books
- CLI commands: `import-all-books`, `export`, `backup`, `restore`
- BookWyrm Anubis DDoS protection bypass (HTTP solver + Playwright fallback)
- Rate limiting, circuit breaker, and retry logic for external API calls
- SQLite database with encrypted credential storage
- Docker deployment with security hardening (read-only filesystem, capability drops)
- Pre-commit hooks: black, isort, ruff, mypy, bandit, detect-secrets, pip-audit

### Security
- All credentials encrypted at rest using Fernet symmetric encryption
- CSRF protection on BookWyrm session requests
- Input validation via Pydantic schemas
- API docs disabled in production (`DEV_MODE=false`)
- No secrets committed (detect-secrets pre-commit hook enforced)

# New Project Checklist

Complete checklist for setting up a new project from templates.

---

## Required Files (Create Immediately)

- [ ] **`.env`** — Environment variables (NEVER commit)
- [ ] **`.env.example`** — Template with placeholder values
- [ ] **`.gitignore`** — Git exclusions (see below)
- [ ] **`.dockerignore`** — Docker exclusions (see below)
- [ ] **`README.md`** — Project overview (reference env vars, don't hardcode)
- [ ] **`CLAUDE.md`** — Project documentation (see template)
- [ ] **`TROUBLESHOOT.md`** — Known issues and solutions
- [ ] **`MASTER_TODO.md`** — Project task tracking

---

## Required CLAUDE.md Sections

Every project CLAUDE.md must include:

- [ ] Project overview (what it does)
- [ ] Tech stack
- [ ] Build commands
- [ ] Test commands
- [ ] Architecture overview
- [ ] Environment variables reference
- [ ] Deployment instructions

---

## Required .gitignore Entries

```gitignore
# Environment
.env
.env.*
.env.local

# Dependencies
node_modules/
vendor/
__pycache__/
venv/
.venv/

# Build outputs
dist/
build/
.next/
out/
target/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# OS
.DS_Store
Thumbs.db

# Testing
coverage/
.coverage
.pytest_cache/
htmlcov/

# Logs
*.log
logs/
```

---

## Required .dockerignore Entries

```dockerignore
# Environment
.env*

# Git
.git/
.gitignore
.gitattributes

# Dependencies
node_modules/
venv/
.venv/
__pycache__/

# Documentation
*.md
docs/
.claude/

# IDE
.vscode/
.idea/

# Testing
tests/
coverage/
.pytest_cache/

# CI/CD
.github/
.gitea/
```

---

## Security Checklist

- [ ] `.env` is in `.gitignore`
- [ ] No hardcoded credentials in code
- [ ] All secrets use environment variables
- [ ] `.env.example` has placeholder values only
- [ ] Pre-commit hooks installed and working
- [ ] Security rules submodule added (`.claude/rules/`)

---

## CI/CD Setup

Choose one:

- [ ] **GitHub Actions**: Create `.github/workflows/ci.yml`
- [ ] **Gitea Actions**: Create `.gitea/workflows/pre-commit.yml`

Required checks:
- [ ] Tests pass
- [ ] Linter passes (no warnings)
- [ ] TypeScript compiles (if applicable)
- [ ] No secrets in staged files
- [ ] Build succeeds

---

## Pre-commit Hooks

### Node.js (Husky)
```bash
npm install --save-dev husky lint-staged
npx husky install
npx husky add .husky/pre-commit "npm test"
```

### Python (pre-commit framework)
```bash
pip install pre-commit
pre-commit install
```

Create `.pre-commit-config.yaml`:
```yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-added-large-files
      - id: detect-private-key
  - repo: https://github.com/psf/black
    rev: 23.12.1
    hooks:
      - id: black
```

---

## Quality Gates

### Before First Commit
- [ ] All tests pass
- [ ] Linter passes with no warnings
- [ ] Build succeeds
- [ ] No secrets in code or config
- [ ] README is complete

### File Size Limits
- [ ] No file > 300 lines (split if larger)
- [ ] No function > 50 lines (refactor if larger)

---

## Post-Setup Verification

```bash
# Test build
npm run build    # Node.js
python -m build  # Python
docker build .   # Docker

# Run tests
npm test         # Node.js
pytest           # Python

# Run linter
npm run lint     # Node.js
flake8 src/      # Python

# Verify git status
git status       # Should show no .env files staged
```

---

## Ready to Push

- [ ] All checks above completed
- [ ] Remote repository created
- [ ] First commit made
- [ ] Branch protection rules set (if applicable)

```bash
git remote add origin ssh://git@192.168.0.163:555/twebb/<repo>.git
git push -u origin main
```

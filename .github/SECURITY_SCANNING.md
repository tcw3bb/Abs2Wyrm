# Security Scanning

This repository uses a multi-layered security scanning approach in CI/CD to detect vulnerabilities, secrets, and code issues.

## Tools

| Tool | Purpose | False Positive Rate | Blocking |
|------|---------|---------------------|----------|
| **Gitleaks** | Secret scanning | ~5% | Yes |
| **Semgrep** | SAST code analysis | 10-20% | Yes (ERROR severity only) |
| **Trivy** | Container/dependency vulnerabilities | <5% | No (informational) |
| **Bandit** | Python-specific security | ~10% | Yes (HIGH severity only) |

## Running Locally

### All Scans
```bash
# Run all security scans
make security-scan

# Or run individually:
```

### Gitleaks (Secret Scanning)
```bash
# Install
brew install gitleaks  # macOS
# or
docker pull zricethezav/gitleaks:latest

# Run scan
gitleaks detect --source . --verbose

# Scan specific files
gitleaks detect --source . --log-opts="--all -- path/to/file.py"
```

### Semgrep (SAST)
```bash
# Install
pip install semgrep
# or
brew install semgrep

# Run with project config
semgrep --config .semgrep.yml

# Run with remote rulesets
semgrep --config auto \
  --config p/security-audit \
  --config p/secrets \
  --config p/owasp-top-ten

# Scan specific files
semgrep --config auto src/api/users.py
```

### Trivy (Dependencies/Containers)
```bash
# Install
brew install aquasecurity/trivy/trivy

# Scan filesystem for vulnerabilities
trivy fs .

# Scan Docker image
trivy image abs2wyrm:latest

# Scan with severity filter
trivy fs . --severity CRITICAL,HIGH
```

### Bandit (Python Security)
```bash
# Install
pip install bandit[toml]

# Run scan
bandit -r src/ -ll

# Generate report
bandit -r src/ -f json -o bandit-report.json
```

## CI/CD Integration

### Workflow: `.github/workflows/security.yml`

The security workflow runs on:
- Every pull request
- Pushes to `main`/`master`/`develop` branches
- Daily at 2 AM UTC (scheduled scan)
- Manual trigger via GitHub Actions UI

### Scan Behavior

**Blocking (fails PR):**
- Gitleaks finds any secrets
- Semgrep finds ERROR-severity issues
- Bandit finds HIGH-severity Python issues

**Non-blocking (informational only):**
- Trivy vulnerability findings (logged as warnings)
- Semgrep WARNING-severity findings
- Bandit MEDIUM-severity findings

### Results

All scan results are uploaded as artifacts and summarized in the GitHub Actions summary page.

## Configuration Files

### `.gitleaks.toml`
Configures secret detection:
- Allowlists test files (`.env.test`, test scripts)
- Ignores example/placeholder values
- Uses default Gitleaks rules + custom exceptions

### `.semgrep.yml`
Custom SAST rules:
- Detects hardcoded secrets in production code
- Validates SQLAlchemy query safety
- Flags unsafe innerHTML usage
- Excludes migrations and test fixtures

## Common False Positives

### Gitleaks
- **Test configuration files**: Already allowlisted in `.gitleaks.toml`
- **Git history**: Old commits with test credentials - use baseline to ignore

### Semgrep
- **innerHTML with escaping**: Pattern matching doesn't always recognize `escapeHtml()`
- **SQLAlchemy execute()**: ORM usage is safe, but flagged for manual review

### Bandit
- **Assert statements**: B101 warnings in tests (safe in test code)
- **Hardcoded bind address**: B104 for 0.0.0.0 in server configs (expected)

## Baseline Configuration

To establish a baseline and only flag new issues:

### Gitleaks Baseline
```bash
# Create baseline report
gitleaks detect --source . --report-path .gitleaks-baseline.json

# Future scans compare against baseline
gitleaks detect --source . --baseline-path .gitleaks-baseline.json
```

### Semgrep Baseline
```bash
# Create baseline
semgrep --config auto --baseline-commit $(git rev-parse HEAD) --json -o .semgrep-baseline.json

# Use in CI
semgrep --config auto --baseline .semgrep-baseline.json
```

## Ship-Safe Analysis

See [`docs/ship-safe-3-5.md`](../docs/ship-safe-3-5.md) and [`docs/ship-safe-cicd-analysis.md`](../docs/ship-safe-cicd-analysis.md) for analysis of why ship-safe was NOT added to CI/CD (85-90% false positive rate).

## Security Review Documentation

- **Comprehensive security review**: [`docs/security-review-3-5.md`](../docs/security-review-3-5.md)
- **Applied security fixes**: [`docs/security-fixes-3-5.md`](../docs/security-fixes-3-5.md)
- **Ship-safe validation**: [`docs/ship-safe-3-5.md`](../docs/ship-safe-3-5.md)
- **CI/CD tool analysis**: [`docs/ship-safe-cicd-analysis.md`](../docs/ship-safe-cicd-analysis.md)

## Updating Rules

### Adding New Gitleaks Allowlist Entry
```toml
# .gitleaks.toml
[allowlist]
paths = [
  '''new-test-file-pattern\.sh$''',
]
```

### Adding Custom Semgrep Rule
```yaml
# .semgrep.yml
rules:
  - id: custom-rule-name
    pattern: dangerous_function(...)
    severity: ERROR
    languages: [python]
    message: "Avoid dangerous_function - use safe_function instead"
```

## Support

For security questions or to report vulnerabilities:
- Open a GitHub issue (for non-sensitive bugs)
- Email security contact (for sensitive disclosures)

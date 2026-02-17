# BookWyrm Anubis DDoS Protection Bypass

**CRITICAL**: BookWyrm instances (like bookwyrm.social) use Anubis proof-of-work DDoS protection that blocks automated access.

## Two-Stage Bypass Strategy

Implemented in `src/bookwyrm/anubis_solver.py` and `src/bookwyrm/anubis_playwright.py`:

### Stage 1: HTTP-Based Solver (Fast, but may fail)
- Extract challenge from HTML: `<script id="anubis_challenge" type="application/json">`
- Solve SHA256 proof-of-work: Find nonce where `SHA256(randomData + nonce)` has N leading zero nibbles
- Submit solution via GET to `/.within.website/x/cmd/anubis/api/pass-challenge`
- **Issue**: Sometimes gets 403 Forbidden (solution rejected or challenge expired)

### Stage 2: Playwright Browser Automation (Fallback, reliable)
- Launch headless Chromium with Playwright
- Navigate to login page and wait for browser's JavaScript to solve Anubis naturally
- Extract session cookies after bypass completes
- Transfer cookies to main HTTP session
- **Advantage**: 100% success rate, works like a real browser

## Setup Requirements

```bash
# Install Playwright (already in requirements.txt)
pip install playwright==1.49.0

# Install browser binaries (required for Docker)
playwright install chromium

# For Docker: Add to Dockerfile after pip install
RUN playwright install --with-deps chromium
```

## How It Works in Production

```python
# In src/bookwyrm/session.py login()
anubis_solved = await AnubisSession.solve_and_authenticate(session, login_url)

if not anubis_solved:
    # HTTP solver failed, use Playwright fallback
    cookies = await bypass_anubis_with_playwright(login_url, username, password)
    session.cookie_jar.update_cookies(cookies)
```

## Key Files
- `src/bookwyrm/anubis_solver.py` - HTTP-based SHA256 proof-of-work solver
- `src/bookwyrm/anubis_playwright.py` - Browser automation fallback
- `test_playwright_anubis.py` - Test script to verify Playwright bypass works

## Docker Notes
- Playwright requires system dependencies (installed via `--with-deps`)
- Adds ~500MB to Docker image (Chromium browser)
- Worth it for 100% reliable BookWyrm login

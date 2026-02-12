# Security Headers Documentation

This document explains the security headers implemented in the audiobook-storygraph application and how to configure them.

## Overview

The application automatically adds security headers to all HTTP responses to protect against common web vulnerabilities. These headers are implemented via the `SecurityHeadersMiddleware` and can be configured through environment variables.

## Headers Implemented

### 1. X-Frame-Options

**Purpose**: Prevents clickjacking attacks by controlling whether the page can be displayed in frames/iframes.

**Value**: `DENY`

**Protection**: Completely prevents the page from being displayed in any frame, even from the same origin.

**Why DENY**: Since this is a backend API service with minimal UI, we don't need iframe support. Using DENY provides maximum protection.

### 2. X-Content-Type-Options

**Purpose**: Prevents MIME sniffing attacks where browsers try to guess content types.

**Value**: `nosniff`

**Protection**: Forces browsers to respect the declared Content-Type header, preventing execution of scripts disguised as other file types.

**Example Attack Prevented**: An attacker uploads a file named `image.jpg` that contains JavaScript. Without this header, some browsers might execute it as JavaScript.

### 3. X-XSS-Protection

**Purpose**: Enables the browser's built-in XSS (Cross-Site Scripting) filter.

**Value**: `1; mode=block`

**Protection**: When XSS is detected, the browser blocks the page entirely rather than sanitizing it.

**Note**: Modern browsers with CSP don't need this, but we include it for older browsers.

### 4. Strict-Transport-Security (HSTS)

**Purpose**: Forces all connections to use HTTPS, preventing protocol downgrade attacks.

**Value**: `max-age=31536000; includeSubDomains`

**Parameters**:
- `max-age=31536000`: Enforce HTTPS for 1 year (31,536,000 seconds)
- `includeSubDomains`: Apply to all subdomains

**Important**: This header is ONLY added when:
1. The application is accessed over HTTPS
2. HSTS is enabled in configuration
3. The header isn't already set by the endpoint

**Production Setup**: When behind a reverse proxy (nginx, Caddy, Traefik), the proxy should terminate SSL and set the `X-Forwarded-Proto: https` header. The middleware detects this and adds HSTS appropriately.

### 5. Content-Security-Policy (CSP)

**Purpose**: Controls which resources (scripts, styles, images, etc.) can be loaded, preventing XSS and data injection attacks.

**Value**:
```
default-src 'self';
script-src 'self';
style-src 'self' 'unsafe-inline';
img-src 'self' data:;
font-src 'self';
connect-src 'self';
frame-ancestors 'none'
```

**Directives Explained**:

- **`default-src 'self'`**: By default, only load resources from the same origin
- **`script-src 'self'`**: Only execute JavaScript from the same origin (no inline scripts, no external scripts)
- **`style-src 'self' 'unsafe-inline'`**: Load stylesheets from same origin, allow inline styles (needed for FastAPI docs)
- **`img-src 'self' data:`**: Load images from same origin or data URIs (needed for FastAPI docs)
- **`font-src 'self'`**: Load fonts from same origin only
- **`connect-src 'self'`**: Only make AJAX/WebSocket connections to same origin
- **`frame-ancestors 'none'`**: Don't allow this page to be framed (similar to X-Frame-Options)

**Why `unsafe-inline` for styles**: FastAPI's auto-generated documentation (Swagger UI) uses inline styles. In a production API, this is acceptable since the docs are typically on a separate subdomain or protected route.

### 6. Referrer-Policy

**Purpose**: Controls how much referrer information is sent with requests.

**Value**: `strict-origin-when-cross-origin`

**Behavior**:
- Same-origin requests: Send full URL
- Cross-origin HTTPS→HTTPS: Send origin only (e.g., `https://example.com`)
- Cross-origin HTTPS→HTTP: Send nothing (prevents leaking HTTPS URLs to HTTP sites)

**Why This Policy**: Balances privacy (doesn't leak full URLs to other sites) with functionality (sends origin for analytics/debugging).

### 7. Permissions-Policy

**Purpose**: Controls which browser features and APIs can be used.

**Value**: `geolocation=(), microphone=(), camera=(), payment=()`

**Disabled Features**:
- **Geolocation**: App doesn't need location tracking
- **Microphone**: No audio input needed
- **Camera**: No video/photo capture needed
- **Payment**: No payment processing in this app

**Security Benefit**: Even if an XSS vulnerability exists, attackers cannot access these sensitive browser APIs.

## Configuration

### Environment Variables

Add these to your `.env` file:

```bash
# Enable/disable security headers entirely
SECURITY_HEADERS_ENABLED=true

# Enable/disable HSTS (only applies to HTTPS connections)
HSTS_ENABLED=true

# HSTS max-age in seconds (default: 31536000 = 1 year)
HSTS_MAX_AGE=31536000

# Enable/disable Content Security Policy
CSP_ENABLED=true
```

### Configuration in Code

The settings are loaded from `src/config.py`:

```python
from src.config import get_settings

settings = get_settings()

# Access settings
if settings.security_headers_enabled:
    print(f"HSTS max-age: {settings.hsts_max_age} seconds")
```

### Disabling Headers

To disable all security headers (not recommended):

```bash
SECURITY_HEADERS_ENABLED=false
```

To disable only HSTS (e.g., for local development):

```bash
HSTS_ENABLED=false
```

To disable only CSP (if it conflicts with external resources):

```bash
CSP_ENABLED=false
```

## Production Deployment

### Reverse Proxy Setup

When deploying behind a reverse proxy, ensure the proxy:

1. **Terminates SSL/TLS**: Proxy handles HTTPS, forwards HTTP to app
2. **Sets X-Forwarded-Proto**: Tells the app the original protocol was HTTPS
3. **Doesn't add conflicting headers**: Let the app handle security headers

#### Nginx Example

```nginx
server {
    listen 443 ssl http2;
    server_name api.example.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;  # Important!
    }
}
```

#### Caddy Example

```caddy
api.example.com {
    reverse_proxy localhost:8000 {
        header_up X-Forwarded-Proto {scheme}
    }
}
```

Caddy automatically handles SSL and sets `X-Forwarded-Proto`.

### Docker Compose Example

```yaml
services:
  app:
    image: audiobook-storygraph:latest
    environment:
      - SECURITY_HEADERS_ENABLED=true
      - HSTS_ENABLED=true
      - HSTS_MAX_AGE=31536000
      - CSP_ENABLED=true
    ports:
      - "8000:8000"
```

## Customizing CSP

If you need to modify the Content Security Policy (e.g., to allow external resources), edit `src/middleware/security_headers.py`:

```python
def _get_csp_policy(self) -> str:
    return (
        "default-src 'self'; "
        "script-src 'self' https://cdn.example.com; "  # Allow scripts from CDN
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "  # Allow images from any HTTPS source
        "font-src 'self'; "
        "connect-src 'self'; "
        "frame-ancestors 'none'"
    )
```

**Warning**: Weakening CSP reduces security. Only add sources you trust.

## Testing Headers

### Using curl

```bash
# Test headers on HTTP
curl -I http://localhost:8000/health

# Test headers on HTTPS (HSTS should be present)
curl -I https://api.example.com/health

# Test with X-Forwarded-Proto (simulate reverse proxy)
curl -I -H "X-Forwarded-Proto: https" http://localhost:8000/health
```

### Expected Output

```
HTTP/1.1 200 OK
x-frame-options: DENY
x-content-type-options: nosniff
x-xss-protection: 1; mode=block
content-security-policy: default-src 'self'; script-src 'self'; ...
referrer-policy: strict-origin-when-cross-origin
permissions-policy: geolocation=(), microphone=(), camera=(), payment=()
strict-transport-security: max-age=31536000; includeSubDomains  # Only on HTTPS
```

### Using Browser DevTools

1. Open your browser's DevTools (F12)
2. Go to the Network tab
3. Make a request to your API
4. Click on the request
5. View the Response Headers section
6. Verify all security headers are present

### Automated Testing

Run the unit tests:

```bash
pytest tests/unit/test_security_headers.py -v
```

## Security Header Scanner Tools

Validate your headers using online tools:

- **Mozilla Observatory**: https://observatory.mozilla.org/
- **Security Headers**: https://securityheaders.com/
- **SSL Labs**: https://www.ssllabs.com/ssltest/ (for SSL/TLS and HSTS)

## Troubleshooting

### HSTS Not Added

**Symptom**: `Strict-Transport-Security` header missing on HTTPS

**Solutions**:
1. Verify HSTS is enabled: `HSTS_ENABLED=true`
2. Check request is over HTTPS (or `X-Forwarded-Proto: https` is set)
3. Verify reverse proxy is setting `X-Forwarded-Proto` correctly
4. Check logs for "HSTS header added" debug message

### CSP Breaking Functionality

**Symptom**: Resources not loading, console shows CSP violations

**Solutions**:
1. Check browser console for specific violations
2. Temporarily disable CSP: `CSP_ENABLED=false`
3. Update CSP policy to allow required sources
4. Use `Content-Security-Policy-Report-Only` header for testing (requires code change)

### Headers Not Applied to Some Endpoints

**Symptom**: Security headers missing on specific routes

**Solutions**:
1. Verify middleware is registered in `src/main.py`
2. Check endpoint doesn't set headers explicitly (which would override)
3. Ensure middleware is added AFTER CORS middleware

## Best Practices

1. **Always Enable in Production**: Set `SECURITY_HEADERS_ENABLED=true`
2. **Use HTTPS**: HSTS only works over HTTPS
3. **Test After Changes**: Run tests and manual checks after modifying CSP
4. **Monitor for Violations**: Use CSP reporting to detect issues
5. **Don't Override Without Reason**: Default policies are secure
6. **Keep HSTS Max-Age High**: Use 1 year (31536000 seconds) in production
7. **Document Exceptions**: If you weaken CSP, document why

## References

- [OWASP Secure Headers Project](https://owasp.org/www-project-secure-headers/)
- [MDN Web Security](https://developer.mozilla.org/en-US/docs/Web/Security)
- [Content Security Policy Reference](https://content-security-policy.com/)
- [HSTS Preload List](https://hstspreload.org/)

## Related Documentation

- [SECURITY.md](../SECURITY.md) - Overall security documentation
- [DEPLOYMENT.md](../DEPLOYMENT.md) - Deployment and reverse proxy setup
- [CONFIGURATION.md](../CONFIGURATION.md) - Environment variable configuration

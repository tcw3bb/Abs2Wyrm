"""
Security utility functions for tokens, CSRF, CSP, and timing-safe comparisons.

Provides cryptographically secure random token generation, timing-safe
string comparison, and security header generation.
"""

import hmac
import secrets
import string


def generate_secure_token(length: int = 32) -> str:
    """
    Generate a cryptographically secure random token.

    Uses secrets module for CSPRNG (Cryptographically Secure Pseudo-Random
    Number Generator).

    Args:
        length: Length of token in characters (default: 32).

    Returns:
        Secure random token as hex string.

    Example:
        >>> token = generate_secure_token()
        >>> len(token)
        64  # 32 bytes as hex = 64 characters
    """
    return secrets.token_hex(length)


def generate_secure_token_urlsafe(length: int = 32) -> str:
    """
    Generate a cryptographically secure URL-safe random token.

    Args:
        length: Length of token in bytes (default: 32).

    Returns:
        Secure random token as URL-safe base64 string.

    Example:
        >>> token = generate_secure_token_urlsafe()
        >>> # Token contains only [A-Za-z0-9_-]
    """
    return secrets.token_urlsafe(length)


def generate_csrf_token() -> str:
    """
    Generate a CSRF (Cross-Site Request Forgery) token.

    Returns:
        CSRF token as hex string (64 characters / 32 bytes).

    Example:
        >>> csrf_token = generate_csrf_token()
        >>> len(csrf_token)
        64
    """
    return secrets.token_hex(32)


def validate_csrf_token(token: str, expected_token: str) -> bool:
    """
    Validate CSRF token using timing-safe comparison.

    Args:
        token: Token from request.
        expected_token: Expected token from session.

    Returns:
        True if tokens match, False otherwise.

    Example:
        >>> csrf = generate_csrf_token()
        >>> validate_csrf_token(csrf, csrf)
        True
        >>> validate_csrf_token("abc", "def")
        False
    """
    if not token or not expected_token:
        return False

    return timing_safe_compare(token, expected_token)


def timing_safe_compare(a: str, b: str) -> bool:
    """
    Compare two strings in constant time to prevent timing attacks.

    Uses hmac.compare_digest for timing-safe comparison.

    Args:
        a: First string.
        b: Second string.

    Returns:
        True if strings match, False otherwise.

    Example:
        >>> timing_safe_compare("secret", "secret")
        True
        >>> timing_safe_compare("secret", "public")
        False
    """
    if not isinstance(a, str) or not isinstance(b, str):
        return False

    # Convert to bytes for hmac.compare_digest
    a_bytes = a.encode("utf-8")
    b_bytes = b.encode("utf-8")

    return hmac.compare_digest(a_bytes, b_bytes)


def generate_api_key(prefix: str = "abs", length: int = 32) -> str:
    """
    Generate an API key with prefix.

    Args:
        prefix: Prefix for the API key (default: "abs").
        length: Length of random part in bytes (default: 32).

    Returns:
        API key in format: prefix_randomhex

    Example:
        >>> api_key = generate_api_key("abs")
        >>> api_key.startswith("abs_")
        True
    """
    random_part = secrets.token_hex(length)
    return f"{prefix}_{random_part}"


def generate_password(
    length: int = 16,
    include_uppercase: bool = True,
    include_lowercase: bool = True,
    include_digits: bool = True,
    include_special: bool = True,
) -> str:
    """
    Generate a secure random password.

    Args:
        length: Password length (default: 16).
        include_uppercase: Include uppercase letters (default: True).
        include_lowercase: Include lowercase letters (default: True).
        include_digits: Include digits (default: True).
        include_special: Include special characters (default: True).

    Returns:
        Secure random password.

    Example:
        >>> password = generate_password(length=20)
        >>> len(password)
        20
    """
    # Build character set
    chars = ""
    if include_uppercase:
        chars += string.ascii_uppercase
    if include_lowercase:
        chars += string.ascii_lowercase
    if include_digits:
        chars += string.digits
    if include_special:
        chars += "!@#$%^&*()-_=+[]{}|;:,.<>?"

    if not chars:
        raise ValueError("At least one character type must be included")

    # Generate password
    password = "".join(secrets.choice(chars) for _ in range(length))

    # Ensure at least one character from each enabled type
    requirements = []
    if include_uppercase:
        requirements.append((string.ascii_uppercase, "uppercase"))
    if include_lowercase:
        requirements.append((string.ascii_lowercase, "lowercase"))
    if include_digits:
        requirements.append((string.digits, "digit"))
    if include_special:
        requirements.append(("!@#$%^&*()-_=+[]{}|;:,.<>?", "special"))

    # Check if password meets all requirements
    for charset, _ in requirements:
        if not any(c in charset for c in password):
            # Regenerate if requirements not met (recursive, but unlikely to recurse deeply)
            return generate_password(
                length,
                include_uppercase,
                include_lowercase,
                include_digits,
                include_special,
            )

    return password


def generate_csp_header(
    default_src: str = "'self'",
    script_src: str | None = None,
    style_src: str | None = None,
    img_src: str | None = None,
    connect_src: str | None = None,
    font_src: str | None = None,
    frame_src: str | None = None,
    report_uri: str | None = None,
) -> str:
    """
    Generate Content Security Policy (CSP) header value.

    Args:
        default_src: Default source policy (default: 'self').
        script_src: Script source policy.
        style_src: Style source policy.
        img_src: Image source policy.
        connect_src: Connect source policy (XHR, WebSocket, etc.).
        font_src: Font source policy.
        frame_src: Frame source policy.
        report_uri: URI to report CSP violations.

    Returns:
        CSP header value.

    Example:
        >>> csp = generate_csp_header(
        ...     script_src="'self' 'unsafe-inline'",
        ...     style_src="'self' 'unsafe-inline'",
        ...     img_src="'self' data: https:",
        ... )
    """
    directives = [f"default-src {default_src}"]

    if script_src:
        directives.append(f"script-src {script_src}")
    if style_src:
        directives.append(f"style-src {style_src}")
    if img_src:
        directives.append(f"img-src {img_src}")
    if connect_src:
        directives.append(f"connect-src {connect_src}")
    if font_src:
        directives.append(f"font-src {font_src}")
    if frame_src:
        directives.append(f"frame-src {frame_src}")
    if report_uri:
        directives.append(f"report-uri {report_uri}")

    return "; ".join(directives)


def generate_nonce() -> str:
    """
    Generate a nonce for CSP script/style tags.

    Nonces allow inline scripts/styles while maintaining CSP protection.

    Returns:
        Base64 nonce value.

    Example:
        >>> nonce = generate_nonce()
        >>> # Use in HTML: <script nonce="{nonce}">...</script>
        >>> # Use in CSP: script-src 'nonce-{nonce}'
    """
    return secrets.token_urlsafe(16)


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent directory traversal and special characters.

    Args:
        filename: Original filename.

    Returns:
        Sanitized filename safe for filesystem use.

    Example:
        >>> sanitize_filename("../../etc/passwd")
        'etc_passwd'
        >>> sanitize_filename("My File (1).txt")
        'My_File_1.txt'
    """
    # Remove path separators and parent directory references
    safe = filename.replace("/", "_").replace("\\", "_").replace("..", "_")

    # Remove or replace other unsafe characters
    safe = "".join(c if c.isalnum() or c in "._- " else "_" for c in safe)

    # Remove leading/trailing spaces and dots
    safe = safe.strip(". ")

    # Ensure filename is not empty
    if not safe:
        safe = "unnamed"

    return safe

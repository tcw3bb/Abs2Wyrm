"""
Log sanitization utilities to remove sensitive data from log messages.

Prevents accidental logging of passwords, API keys, tokens, emails, and other PII.
"""

import re
from typing import Any

# Regex patterns for sensitive data
PATTERNS = [
    # Passwords
    (re.compile(r"password[=:\s]+[^\s&]+", re.IGNORECASE), "password=**REDACTED**"),
    (re.compile(r"passwd[=:\s]+[^\s&]+", re.IGNORECASE), "passwd=**REDACTED**"),
    (re.compile(r"pwd[=:\s]+[^\s&]+", re.IGNORECASE), "pwd=**REDACTED**"),
    # API Keys and Tokens
    (re.compile(r"api[_-]?key[=:\s]+[^\s&]+", re.IGNORECASE), "api_key=**REDACTED**"),
    (re.compile(r"apikey[=:\s]+[^\s&]+", re.IGNORECASE), "apikey=**REDACTED**"),
    (re.compile(r"token[=:\s]+[^\s&]+", re.IGNORECASE), "token=**REDACTED**"),
    (
        re.compile(r"access[_-]?token[=:\s]+[^\s&]+", re.IGNORECASE),
        "access_token=**REDACTED**",
    ),
    (
        re.compile(r"refresh[_-]?token[=:\s]+[^\s&]+", re.IGNORECASE),
        "refresh_token=**REDACTED**",
    ),
    (re.compile(r"bearer\s+[^\s]+", re.IGNORECASE), "bearer **REDACTED**"),
    # Secret Keys
    (
        re.compile(r"secret[_-]?key[=:\s]+[^\s&]+", re.IGNORECASE),
        "secret_key=**REDACTED**",
    ),
    (re.compile(r"secret[=:\s]+[^\s&]+", re.IGNORECASE), "secret=**REDACTED**"),
    # Encryption Keys
    (
        re.compile(r"encryption[_-]?key[=:\s]+[^\s&]+", re.IGNORECASE),
        "encryption_key=**REDACTED**",
    ),
    # Session IDs and Cookies
    (
        re.compile(r"session[_-]?id[=:\s]+[^\s&;]+", re.IGNORECASE),
        "session_id=**REDACTED**",
    ),
    (re.compile(r"sessionid[=:\s]+[^\s&;]+", re.IGNORECASE), "sessionid=**REDACTED**"),
    (re.compile(r"cookie[s]?[=:\s]+[^\s&]+", re.IGNORECASE), "cookie=**REDACTED**"),
    # Email Addresses (careful - only redact in certain contexts)
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"), "**EMAIL**"),
    # Credit Card Numbers (PAN)
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "**CARD**"),
    # Social Security Numbers (US)
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "**SSN**"),
    # JWT Tokens (eyJ... pattern)
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]*\.eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*\b"),
        "**JWT**",
    ),
    # Authorization Headers
    (
        re.compile(r"Authorization[=:\s]+[^\s&]+", re.IGNORECASE),
        "Authorization=**REDACTED**",
    ),
    # Private Keys (PEM format markers)
    (
        re.compile(
            r"-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----.*?-----END\s+(?:RSA\s+)?PRIVATE\s+KEY-----",
            re.DOTALL,
        ),
        "**PRIVATE_KEY**",
    ),
]


def sanitize_log_message(message: str) -> str:
    """
    Remove sensitive data from log message.

    Applies regex patterns to redact passwords, API keys, tokens, emails,
    credit cards, and other sensitive information.

    Args:
        message: Log message to sanitize.

    Returns:
        Sanitized log message with sensitive data redacted.

    Example:
        >>> sanitize_log_message("Login failed for password=secret123")
        'Login failed for password=**REDACTED**'

        >>> sanitize_log_message("API call with token=abc123xyz")
        'API call with token=**REDACTED**'
    """
    if not message:
        return message

    sanitized = message

    # Apply all patterns
    for pattern, replacement in PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)

    return sanitized


def sanitize_dict(data: dict[str, Any], recursive: bool = True) -> dict[str, Any]:
    """
    Sanitize dictionary by redacting sensitive keys.

    Args:
        data: Dictionary to sanitize.
        recursive: Recursively sanitize nested dictionaries (default: True).

    Returns:
        Sanitized dictionary with sensitive values redacted.

    Example:
        >>> sanitize_dict({"password": "secret", "username": "alice"})
        {'password': '**REDACTED**', 'username': 'alice'}
    """
    if not isinstance(data, dict):
        return data

    # Sensitive key names to redact
    sensitive_keys = {
        "password",
        "passwd",
        "pwd",
        "api_key",
        "apikey",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "secret_key",
        "encryption_key",
        "session_id",
        "sessionid",
        "cookie",
        "cookies",
        "authorization",
        "auth",
        "private_key",
        "credit_card",
        "card_number",
        "ssn",
        "social_security",
    }

    sanitized = {}

    for key, value in data.items():
        key_lower = key.lower().replace("-", "_")

        # Check if key is sensitive
        if any(sensitive in key_lower for sensitive in sensitive_keys):
            sanitized[key] = "**REDACTED**"
        elif recursive and isinstance(value, dict):
            # Recursively sanitize nested dicts
            sanitized[key] = sanitize_dict(value, recursive=True)  # type: ignore[assignment]
        elif recursive and isinstance(value, list):
            # Recursively sanitize lists
            sanitized[key] = [  # type: ignore[assignment]
                sanitize_dict(item, recursive=True) if isinstance(item, dict) else item
                for item in value
            ]
        elif isinstance(value, str):
            # Sanitize string values
            sanitized[key] = sanitize_log_message(value)
        else:
            # Keep value as-is
            sanitized[key] = value

    return sanitized


def sanitize_url(url: str) -> str:
    """
    Sanitize URL by removing sensitive query parameters and credentials.

    Args:
        url: URL to sanitize.

    Returns:
        Sanitized URL with credentials and sensitive params redacted.

    Example:
        >>> sanitize_url("https://user:pass@example.com/api?token=abc123")
        'https://***:***@example.com/api?token=**REDACTED**'
    """
    if not url:
        return url

    # Redact credentials in URL (user:pass@)
    sanitized = re.sub(r"(https?://)([^:/@]+):([^@/]+)@", r"\1***:***@", url)

    # Redact sensitive query parameters
    sensitive_params = ["token", "api_key", "apikey", "password", "secret", "key"]
    for param in sensitive_params:
        sanitized = re.sub(
            rf"([?&]{param}=)[^&\s]+",
            r"\1**REDACTED**",
            sanitized,
            flags=re.IGNORECASE,
        )

    return sanitized


def sanitize_exception_message(exc: Exception) -> str:
    """
    Sanitize exception message to remove sensitive data.

    Args:
        exc: Exception to sanitize.

    Returns:
        Sanitized exception message.

    Example:
        >>> try:
        ...     raise ValueError("Login failed: password=secret123")
        ... except ValueError as e:
        ...     sanitized = sanitize_exception_message(e)
    """
    message = str(exc)
    return sanitize_log_message(message)

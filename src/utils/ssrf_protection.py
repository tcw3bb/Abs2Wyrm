"""
SSRF (Server-Side Request Forgery) protection utilities.

Validates URLs to prevent attackers from making requests to internal/private
network resources or cloud metadata endpoints.
"""

import ipaddress
import socket
from typing import Optional
from urllib.parse import urlparse

import logging

logger = logging.getLogger(__name__)


class SSRFProtectionError(ValueError):
    """Raised when URL validation fails due to SSRF protection."""

    pass


# Private IP ranges to block
PRIVATE_IP_RANGES = [
    ipaddress.ip_network("10.0.0.0/8"),  # Private class A
    ipaddress.ip_network("172.16.0.0/12"),  # Private class B
    ipaddress.ip_network("192.168.0.0/16"),  # Private class C
    ipaddress.ip_network("127.0.0.0/8"),  # Loopback
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local
    ipaddress.ip_network("::1/128"),  # IPv6 loopback
    ipaddress.ip_network("fe80::/10"),  # IPv6 link-local
    ipaddress.ip_network("fc00::/7"),  # IPv6 private
]

# Known cloud metadata endpoints
METADATA_ENDPOINTS = [
    "169.254.169.254",  # AWS, Azure, GCP
    "metadata.google.internal",  # GCP
    "169.254.169.253",  # AWS (secondary)
]

# Allowed schemes
ALLOWED_SCHEMES = ["http", "https"]


def is_private_ip(ip_str: str) -> bool:
    """
    Check if IP address is in a private range.

    Args:
        ip_str: IP address as string.

    Returns:
        True if IP is private, False otherwise.
    """
    try:
        ip = ipaddress.ip_address(ip_str)
        for network in PRIVATE_IP_RANGES:
            if ip in network:
                return True
        return False
    except ValueError:
        # Not a valid IP address
        return False


def is_metadata_endpoint(hostname: str) -> bool:
    """
    Check if hostname is a known cloud metadata endpoint.

    Args:
        hostname: Hostname to check.

    Returns:
        True if hostname is a metadata endpoint, False otherwise.
    """
    hostname_lower = hostname.lower()
    for endpoint in METADATA_ENDPOINTS:
        if hostname_lower == endpoint or hostname_lower.endswith(f".{endpoint}"):
            return True
    return False


def validate_url(
    url: str,
    allow_private: bool = False,
    allow_localhost: bool = False,
    allowed_schemes: Optional[list[str]] = None,
) -> bool:
    """
    Validate URL to prevent SSRF attacks.

    Blocks:
    - Private IP ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
    - Localhost (127.0.0.0/8, ::1)
    - Link-local (169.254.0.0/16)
    - Cloud metadata endpoints (169.254.169.254)
    - Non-HTTP(S) schemes (file://, ftp://, etc.)

    Args:
        url: URL to validate.
        allow_private: Allow private IP ranges (default: False).
        allow_localhost: Allow localhost/loopback (default: False).
        allowed_schemes: List of allowed URL schemes (default: ['http', 'https']).

    Returns:
        True if URL is valid and safe.

    Raises:
        SSRFProtectionError: If URL fails validation.

    Example:
        >>> validate_url("https://example.com")
        True

        >>> validate_url("http://192.168.1.1")
        SSRFProtectionError: URL points to private IP address
    """
    if not url:
        raise SSRFProtectionError("URL cannot be empty")

    # Parse URL
    try:
        parsed = urlparse(url)
    except Exception as e:
        raise SSRFProtectionError(f"Invalid URL format: {e}") from e

    # Validate scheme
    schemes_to_check = allowed_schemes or ALLOWED_SCHEMES
    if parsed.scheme not in schemes_to_check:
        raise SSRFProtectionError(
            f"URL scheme '{parsed.scheme}' not allowed. "
            f"Allowed schemes: {', '.join(schemes_to_check)}"
        )

    # Extract hostname
    hostname = parsed.hostname
    if not hostname:
        raise SSRFProtectionError("URL must contain a hostname")

    # Check for metadata endpoints
    if is_metadata_endpoint(hostname):
        raise SSRFProtectionError(
            f"Access to cloud metadata endpoint '{hostname}' is not allowed"
        )

    # Resolve hostname to IP addresses
    try:
        # Get all IP addresses for hostname
        addr_info = socket.getaddrinfo(hostname, None)
        ip_addresses = [info[4][0] for info in addr_info]
    except socket.gaierror as e:
        raise SSRFProtectionError(f"Failed to resolve hostname '{hostname}': {e}") from e
    except Exception as e:
        raise SSRFProtectionError(f"Error resolving hostname '{hostname}': {e}") from e

    # Check each resolved IP address
    for ip_str in ip_addresses:
        try:
            ip = ipaddress.ip_address(ip_str)

            # Check if IP is loopback
            if ip.is_loopback and not allow_localhost:
                raise SSRFProtectionError(
                    f"URL resolves to localhost address '{ip_str}' which is not allowed"
                )

            # Check if IP is private
            if is_private_ip(ip_str) and not allow_private:
                raise SSRFProtectionError(
                    f"URL resolves to private IP address '{ip_str}' which is not allowed"
                )

            # Check if IP is link-local
            if ip.is_link_local:
                raise SSRFProtectionError(
                    f"URL resolves to link-local address '{ip_str}' which is not allowed"
                )

        except ValueError as e:
            # Invalid IP address (shouldn't happen after getaddrinfo)
            raise SSRFProtectionError(f"Invalid IP address '{ip_str}': {e}") from e

    return True


def validate_url_safe(
    url: str,
    allow_private: bool = False,
    allow_localhost: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Validate URL and return result without raising exception.

    Args:
        url: URL to validate.
        allow_private: Allow private IP ranges (default: False).
        allow_localhost: Allow localhost/loopback (default: False).

    Returns:
        Tuple of (is_valid, error_message).
        If valid: (True, None)
        If invalid: (False, "error message")

    Example:
        >>> is_valid, error = validate_url_safe("http://192.168.1.1")
        >>> if not is_valid:
        ...     print(f"Invalid URL: {error}")
    """
    try:
        validate_url(url, allow_private=allow_private, allow_localhost=allow_localhost)
        return True, None
    except SSRFProtectionError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Unexpected error validating URL: {e}"


def log_blocked_ssrf_attempt(url: str, reason: str, request_id: Optional[str] = None) -> None:
    """
    Log a blocked SSRF attempt.

    Args:
        url: URL that was blocked.
        reason: Reason for blocking.
        request_id: Optional request ID for tracking.
    """
    log_data = {
        "event": "ssrf_attempt_blocked",
        "url": url,
        "reason": reason,
    }
    if request_id:
        log_data["request_id"] = request_id

    logger.warning(f"SSRF attempt blocked: {log_data}")

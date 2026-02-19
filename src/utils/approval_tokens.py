"""
Secure HMAC-based token generation and verification for book create requests.

Tokens contain: request_id, user_id, action, expiry, nonce, signature.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast

ActionType = Literal["approve", "reject"]

TOKEN_SEPARATOR = "."
TOKEN_VERSION = "1"


@dataclass
class ApprovalTokenData:
    """Parsed token data."""

    request_id: int
    user_id: int
    action: ActionType
    expiry: datetime
    nonce: str


def generate_token(
    request_id: int,
    user_id: int,
    action: ActionType,
    secret_key: str,
    expiry_minutes: int = 15,
) -> tuple[str, datetime]:
    """
    Generate a secure approval token.

    Args:
        request_id: The book create request ID
        user_id: The user ID
        action: The action type (approve or reject)
        secret_key: The secret key for HMAC signing
        expiry_minutes: Minutes until token expires

    Returns:
        Tuple of (token string, expiry datetime)
    """
    nonce = secrets.token_urlsafe(16)
    expiry = datetime.now(UTC) + timedelta(minutes=expiry_minutes)
    expiry_ts = str(int(expiry.timestamp()))

    payload = f"{TOKEN_VERSION}{TOKEN_SEPARATOR}{request_id}{TOKEN_SEPARATOR}"
    payload += f"{user_id}{TOKEN_SEPARATOR}{action}{TOKEN_SEPARATOR}"
    payload += f"{expiry_ts}{TOKEN_SEPARATOR}{nonce}"

    signature = _create_signature(payload, secret_key)

    token = f"{payload}{TOKEN_SEPARATOR}{signature}"
    return token, expiry


def hash_token(token: str) -> str:
    """
    Create a hash of the token for storage.

    Args:
        token: The raw token string

    Returns:
        SHA-256 hash of the token
    """
    return hashlib.sha256(token.encode()).hexdigest()


def verify_token(
    token: str,
    expected_request_id: int,
    expected_user_id: int,
    expected_action: ActionType,
    secret_key: str,
) -> ApprovalTokenData | None:
    """
    Verify a token and return its data if valid.

    Args:
        token: The raw token string
        expected_request_id: Expected request ID
        expected_user_id: Expected user ID
        expected_action: Expected action type
        secret_key: The secret key for HMAC verification

    Returns:
        ApprovalTokenData if valid, None otherwise
    """
    parts = token.split(TOKEN_SEPARATOR)
    if len(parts) != 7:
        return None

    version, request_id_str, user_id_str, action, expiry_str, nonce, provided_sig = (
        parts
    )

    if version != TOKEN_VERSION:
        return None

    try:
        request_id = int(request_id_str)
        user_id = int(user_id_str)
        expiry = datetime.fromtimestamp(int(expiry_str), UTC)
    except ValueError:
        return None

    if request_id != expected_request_id or user_id != expected_user_id:
        return None

    if action not in ("approve", "reject"):
        return None

    if action != expected_action:
        return None

    if datetime.now(UTC) > expiry:
        return None

    payload = f"{version}{TOKEN_SEPARATOR}{request_id}{TOKEN_SEPARATOR}"
    payload += f"{user_id}{TOKEN_SEPARATOR}{action}{TOKEN_SEPARATOR}"
    payload += f"{expiry_str}{TOKEN_SEPARATOR}{nonce}"

    expected_sig = _create_signature(payload, secret_key)

    if not hmac.compare_digest(expected_sig, provided_sig):
        return None

    return ApprovalTokenData(
        request_id=request_id,
        user_id=user_id,
        action=cast(ActionType, action),
        expiry=expiry,
        nonce=nonce,
    )


def _create_signature(payload: str, secret_key: str) -> str:
    """Create HMAC-SHA256 signature of payload."""
    return hmac.new(
        secret_key.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()

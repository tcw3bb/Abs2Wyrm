"""Unit tests for approval token utilities."""

import hashlib

from src.utils.approval_tokens import generate_token, hash_token, verify_token


def test_generate_and_verify_approve_token() -> None:
    """Generated approve token verifies with matching claims."""
    token, _ = generate_token(
        request_id=42,
        user_id=7,
        action="approve",
        secret_key="test-secret",
        expiry_minutes=15,
    )

    parsed = verify_token(
        token=token,
        expected_request_id=42,
        expected_user_id=7,
        expected_action="approve",
        secret_key="test-secret",
    )

    assert parsed is not None
    assert parsed.request_id == 42
    assert parsed.user_id == 7
    assert parsed.action == "approve"


def test_verify_token_rejects_wrong_action() -> None:
    """Token verification fails when expected action differs."""
    token, _ = generate_token(
        request_id=9,
        user_id=11,
        action="approve",
        secret_key="test-secret",
        expiry_minutes=15,
    )

    parsed = verify_token(
        token=token,
        expected_request_id=9,
        expected_user_id=11,
        expected_action="reject",
        secret_key="test-secret",
    )

    assert parsed is None


def test_verify_token_rejects_tampered_signature() -> None:
    """Token verification fails when signature is altered."""
    token, _ = generate_token(
        request_id=5,
        user_id=3,
        action="reject",
        secret_key="test-secret",
        expiry_minutes=15,
    )

    pieces = token.split(".")
    pieces[-1] = "0" * len(pieces[-1])
    tampered = ".".join(pieces)

    parsed = verify_token(
        token=tampered,
        expected_request_id=5,
        expected_user_id=3,
        expected_action="reject",
        secret_key="test-secret",
    )

    assert parsed is None


def test_verify_token_rejects_expired_token() -> None:
    """Expired token does not validate."""
    token, _ = generate_token(
        request_id=100,
        user_id=200,
        action="approve",
        secret_key="test-secret",
        expiry_minutes=-1,
    )

    parsed = verify_token(
        token=token,
        expected_request_id=100,
        expected_user_id=200,
        expected_action="approve",
        secret_key="test-secret",
    )

    assert parsed is None


def test_hash_token_sha256_hex() -> None:
    """hash_token matches expected SHA-256 output format."""
    token = "abc.def.ghi"
    expected = hashlib.sha256(token.encode()).hexdigest()
    assert hash_token(token) == expected
    assert len(hash_token(token)) == 64

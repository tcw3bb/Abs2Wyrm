"""
Unit tests for error formatting and sanitization.

Tests error message sanitization, validation error handling,
and proper information disclosure prevention in production vs development.
"""

from src.utils.error_formatter import (
    _is_dev_mode,
    sanitize_error_message,
    sanitize_validation_errors,
)


class TestDevModeDetection:
    """Test development mode detection."""

    def test_is_dev_mode_when_enabled(self, monkeypatch) -> None:
        """Test dev mode is detected when DEV_MODE=true."""
        monkeypatch.setenv("DEV_MODE", "true")
        assert _is_dev_mode() is True

    def test_is_dev_mode_when_disabled(self, monkeypatch) -> None:
        """Test dev mode is disabled when DEV_MODE=false."""
        monkeypatch.setenv("DEV_MODE", "false")
        assert _is_dev_mode() is False

    def test_is_dev_mode_default(self, monkeypatch) -> None:
        """Test dev mode defaults to false when not set."""
        monkeypatch.delenv("DEV_MODE", raising=False)
        assert _is_dev_mode() is False

    def test_is_dev_mode_case_insensitive(self, monkeypatch) -> None:
        """Test dev mode detection is case insensitive."""
        monkeypatch.setenv("DEV_MODE", "TRUE")
        assert _is_dev_mode() is True

        monkeypatch.setenv("DEV_MODE", "True")
        assert _is_dev_mode() is True

        monkeypatch.setenv("DEV_MODE", "FALSE")
        assert _is_dev_mode() is False

    def test_is_dev_mode_invalid_values(self, monkeypatch) -> None:
        """Test dev mode with invalid values defaults to false."""
        monkeypatch.setenv("DEV_MODE", "yes")
        assert _is_dev_mode() is False

        monkeypatch.setenv("DEV_MODE", "1")
        assert _is_dev_mode() is False


class TestSanitizeErrorMessage:
    """Test error message sanitization."""

    def test_sanitize_error_in_production_mode(self, monkeypatch, caplog) -> None:
        """Test error sanitization in production returns generic message."""
        monkeypatch.setenv("DEV_MODE", "false")

        error = ValueError("Database connection failed: password=secret123")
        result = sanitize_error_message(
            error,
            request_path="/api/users",
            request_method="GET",
        )

        assert result["error"] == "Internal server error"
        assert result["message"] == "An unexpected error occurred"
        assert result["path"] == "/api/users"
        assert "exception_type" not in result
        assert "Database connection failed" not in result["message"]

    def test_sanitize_error_in_dev_mode(self, monkeypatch, caplog) -> None:
        """Test error sanitization in dev mode returns detailed message."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError("Database connection failed")
        result = sanitize_error_message(
            error,
            request_path="/api/books",
            request_method="POST",
        )

        assert result["error"] == "Internal server error"
        assert result["message"] == "Database connection failed"
        assert result["exception_type"] == "ValueError"
        assert result["path"] == "/api/books"

    def test_sanitize_error_includes_request_id(self, monkeypatch) -> None:
        """Test error response includes request ID when provided."""
        monkeypatch.setenv("DEV_MODE", "false")

        error = RuntimeError("Internal error")
        result = sanitize_error_message(
            error,
            request_path="/api/sync",
            request_method="POST",
            request_id="req-12345",
        )

        assert result["request_id"] == "req-12345"

    def test_sanitize_error_without_request_id(self, monkeypatch) -> None:
        """Test error response when request ID is not provided."""
        monkeypatch.setenv("DEV_MODE", "false")

        error = RuntimeError("Internal error")
        result = sanitize_error_message(
            error,
            request_path="/api/sync",
            request_method="POST",
        )

        assert "request_id" not in result

    def test_sanitize_error_logs_full_details(self, monkeypatch, caplog) -> None:
        """Test error sanitization logs full exception details server-side."""
        import logging

        caplog.set_level(logging.ERROR)
        monkeypatch.setenv("DEV_MODE", "false")

        error = ValueError("Sensitive database error with credentials")
        sanitize_error_message(
            error,
            request_path="/api/users/123",
            request_method="DELETE",
            request_id="req-abc",
        )

        # Check logs contain full error details
        assert any(
            "Sensitive database error" in record.message for record in caplog.records
        )
        assert any("/api/users/123" in record.message for record in caplog.records)

    def test_sanitize_different_exception_types(self, monkeypatch) -> None:
        """Test sanitization works with different exception types."""
        monkeypatch.setenv("DEV_MODE", "true")

        # Test various exception types
        exceptions = [
            ValueError("Value error"),
            TypeError("Type error"),
            RuntimeError("Runtime error"),
            KeyError("missing_key"),
            AttributeError("'NoneType' object has no attribute 'id'"),
        ]

        for exc in exceptions:
            result = sanitize_error_message(
                exc,
                request_path="/api/test",
                request_method="GET",
            )
            assert result["exception_type"] == type(exc).__name__
            assert result["message"] == str(exc)

    def test_sanitize_error_with_empty_message(self, monkeypatch) -> None:
        """Test sanitization handles exceptions with empty messages."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError("")
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="GET",
        )

        assert result["message"] == ""
        assert result["exception_type"] == "ValueError"

    def test_sanitize_error_with_special_characters(self, monkeypatch) -> None:
        """Test sanitization handles special characters in error messages."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError("Error: <script>alert('xss')</script>")
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="POST",
        )

        assert result["message"] == "Error: <script>alert('xss')</script>"

    def test_sanitize_error_with_unicode(self, monkeypatch) -> None:
        """Test sanitization handles unicode characters."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError("错误: 测试 🔥")
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="GET",
        )

        assert result["message"] == "错误: 测试 🔥"


class TestSanitizeValidationErrors:
    """Test validation error sanitization."""

    def test_sanitize_validation_errors_removes_paths(self, monkeypatch) -> None:
        """Test validation errors have file paths removed."""
        monkeypatch.setenv("DEV_MODE", "false")

        errors = [
            {
                "loc": ["body", "email"],
                "msg": "Error in /home/user/project/src/models/user.py",
                "type": "value_error",
            }
        ]

        result = sanitize_validation_errors(errors)

        assert "[internal path]" in result[0]["msg"]
        assert "/home/user/project/src" not in result[0]["msg"]

    def test_sanitize_validation_errors_removes_absolute_paths(
        self, monkeypatch
    ) -> None:
        """Test absolute file paths are removed from validation errors."""
        monkeypatch.setenv("DEV_MODE", "false")

        errors = [
            {
                "loc": ["query", "limit"],
                "msg": "File /usr/local/lib/python3.11/validators.py raised error",
                "type": "type_error",
            }
        ]

        result = sanitize_validation_errors(errors)

        assert "[file]" in result[0]["msg"]
        assert "/usr/local/lib" not in result[0]["msg"]

    def test_sanitize_validation_errors_preserves_useful_info(
        self, monkeypatch
    ) -> None:
        """Test validation error sanitization preserves useful information."""
        errors = [
            {
                "loc": ["body", "username"],
                "msg": "field required",
                "type": "value_error.missing",
            }
        ]

        result = sanitize_validation_errors(errors)

        assert result[0]["loc"] == ["body", "username"]
        assert result[0]["msg"] == "field required"
        assert result[0]["type"] == "value_error.missing"

    def test_sanitize_validation_errors_removes_ctx_in_production(
        self, monkeypatch
    ) -> None:
        """Test sensitive context is removed in production."""
        monkeypatch.setenv("DEV_MODE", "false")

        errors = [
            {
                "loc": ["body", "age"],
                "msg": "value is not a valid integer",
                "type": "type_error.integer",
                "ctx": {
                    "error": "ValueError: invalid literal",
                    "class_name": "User",
                    "reason": "Internal validation failed",
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # Context should be removed or filtered
        assert "error" not in result[0].get("ctx", {})
        assert "class_name" not in result[0].get("ctx", {})
        assert "reason" not in result[0].get("ctx", {})

    def test_sanitize_validation_errors_preserves_ctx_in_dev(self, monkeypatch) -> None:
        """Test context is preserved in development mode."""
        monkeypatch.setenv("DEV_MODE", "true")

        errors = [
            {
                "loc": ["body", "age"],
                "msg": "value is not a valid integer",
                "type": "type_error.integer",
                "ctx": {
                    "expected": "int",
                    "actual": "str",
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # Context should be preserved in dev mode
        assert result[0]["ctx"]["expected"] == "int"
        assert result[0]["ctx"]["actual"] == "str"

    def test_sanitize_validation_errors_handles_multiple_errors(self) -> None:
        """Test sanitization handles multiple validation errors."""
        errors = [
            {
                "loc": ["body", "email"],
                "msg": "invalid email format",
                "type": "value_error.email",
            },
            {
                "loc": ["body", "age"],
                "msg": "ensure this value is greater than 0",
                "type": "value_error.number.not_gt",
            },
            {
                "loc": ["body", "password"],
                "msg": "password too short",
                "type": "value_error.any_str.min_length",
            },
        ]

        result = sanitize_validation_errors(errors)

        assert len(result) == 3
        assert all("loc" in error for error in result)
        assert all("msg" in error for error in result)

    def test_sanitize_validation_errors_empty_list(self) -> None:
        """Test sanitization handles empty error list."""
        errors = []
        result = sanitize_validation_errors(errors)
        assert result == []

    def test_sanitize_validation_errors_no_ctx(self) -> None:
        """Test sanitization handles errors without context."""
        errors = [
            {
                "loc": ["body", "name"],
                "msg": "field required",
                "type": "value_error.missing",
            }
        ]

        result = sanitize_validation_errors(errors)

        assert "ctx" not in result[0]
        assert result[0]["msg"] == "field required"

    def test_sanitize_validation_errors_preserves_nested_locations(self) -> None:
        """Test sanitization preserves nested field locations."""
        errors = [
            {
                "loc": ["body", "address", "street", "number"],
                "msg": "field required",
                "type": "value_error.missing",
            }
        ]

        result = sanitize_validation_errors(errors)

        assert result[0]["loc"] == ["body", "address", "street", "number"]


class TestErrorFormatterEdgeCases:
    """Test edge cases in error formatting."""

    def test_sanitize_error_with_none_values(self, monkeypatch) -> None:
        """Test sanitization handles None values gracefully."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError(None)
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="GET",
        )

        assert result["message"] == "None"

    def test_sanitize_error_very_long_message(self, monkeypatch) -> None:
        """Test sanitization handles very long error messages."""
        monkeypatch.setenv("DEV_MODE", "true")

        long_message = "Error: " + "x" * 10000
        error = ValueError(long_message)
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="POST",
        )

        assert result["message"] == long_message
        assert len(result["message"]) == len(long_message)

    def test_sanitize_error_multiline_message(self, monkeypatch) -> None:
        """Test sanitization handles multiline error messages."""
        monkeypatch.setenv("DEV_MODE", "true")

        error = ValueError("Line 1\nLine 2\nLine 3")
        result = sanitize_error_message(
            error,
            request_path="/api/test",
            request_method="GET",
        )

        assert "Line 1" in result["message"]
        assert "Line 2" in result["message"]
        assert "Line 3" in result["message"]

    def test_sanitize_validation_errors_with_nested_ctx(self, monkeypatch) -> None:
        """Test sanitization handles nested context objects."""
        monkeypatch.setenv("DEV_MODE", "false")

        errors = [
            {
                "loc": ["body", "data"],
                "msg": "validation error",
                "type": "value_error",
                "ctx": {
                    "nested": {"error": "deep error", "safe_field": "value"},
                    "error": "top level error",
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # Sensitive keys should be filtered
        assert "error" not in result[0].get("ctx", {})

    def test_sanitize_error_different_request_methods(self, monkeypatch) -> None:
        """Test sanitization works with different HTTP methods."""
        monkeypatch.setenv("DEV_MODE", "false")

        methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
        error = ValueError("Test error")

        for method in methods:
            result = sanitize_error_message(
                error,
                request_path="/api/test",
                request_method=method,
            )
            assert result["error"] == "Internal server error"
            assert result["path"] == "/api/test"

    def test_sanitize_error_different_paths(self, monkeypatch) -> None:
        """Test sanitization preserves different request paths."""
        monkeypatch.setenv("DEV_MODE", "false")

        paths = [
            "/api/users",
            "/api/books/123",
            "/api/sync/progress",
            "/health",
            "/",
        ]
        error = ValueError("Test error")

        for path in paths:
            result = sanitize_error_message(
                error,
                request_path=path,
                request_method="GET",
            )
            assert result["path"] == path

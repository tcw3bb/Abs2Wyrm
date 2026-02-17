"""
Tests for error message sanitization utilities.
"""

import os
from unittest.mock import patch

import pytest

from src.utils.error_formatter import sanitize_error_message, sanitize_validation_errors


class TestSanitizeErrorMessage:
    """Tests for sanitize_error_message function."""

    @pytest.fixture
    def sample_exception(self):
        """Create a sample exception."""
        return ValueError(
            "Database connection failed: Connection to 192.168.1.100:5432 timed out"
        )

    @patch.dict(os.environ, {"DEV_MODE": "false"})
    def test_production_mode_generic_message(self, sample_exception):
        """Test that production mode returns generic error message."""
        result = sanitize_error_message(
            exc=sample_exception,
            request_path="/api/users",
            request_method="POST",
            request_id="test-123",
        )

        assert result["error"] == "Internal server error"
        assert result["message"] == "An unexpected error occurred"
        assert result["path"] == "/api/users"
        assert result["request_id"] == "test-123"
        assert "exception_type" not in result

    @patch.dict(os.environ, {"DEV_MODE": "true"})
    def test_dev_mode_detailed_message(self, sample_exception):
        """Test that dev mode returns detailed error message."""
        result = sanitize_error_message(
            exc=sample_exception,
            request_path="/api/users",
            request_method="POST",
            request_id="test-123",
        )

        assert result["error"] == "Internal server error"
        assert result["message"] == str(sample_exception)
        assert "Database connection failed" in result["message"]
        assert result["path"] == "/api/users"
        assert result["request_id"] == "test-123"
        assert result["exception_type"] == "ValueError"

    @patch.dict(os.environ, {"DEV_MODE": "false"})
    def test_production_mode_no_sensitive_data(self, sample_exception):
        """Test that production mode doesn't leak sensitive information."""
        result = sanitize_error_message(
            exc=sample_exception,
            request_path="/api/users",
            request_method="POST",
        )

        # Should not contain IP address or port
        message = result["message"]
        assert "192.168.1.100" not in message
        assert "5432" not in message
        assert "Database connection failed" not in message

    @patch.dict(os.environ, {}, clear=True)
    def test_defaults_to_production_mode(self, sample_exception):
        """Test that missing DEV_MODE defaults to production mode."""
        result = sanitize_error_message(
            exc=sample_exception,
            request_path="/api/test",
            request_method="GET",
        )

        assert result["message"] == "An unexpected error occurred"
        assert "exception_type" not in result

    @patch.dict(os.environ, {"DEV_MODE": "false"})
    def test_optional_request_id(self, sample_exception):
        """Test that request_id is optional."""
        result = sanitize_error_message(
            exc=sample_exception,
            request_path="/api/test",
            request_method="GET",
        )

        assert "request_id" not in result


class TestSanitizeValidationErrors:
    """Tests for sanitize_validation_errors function."""

    @pytest.fixture
    def sample_validation_errors(self):
        """Create sample validation errors."""
        return [
            {
                "loc": ["body", "username"],
                "msg": "field required",
                "type": "value_error.missing",
            },
            {
                "loc": ["body", "email"],
                "msg": "value is not a valid email address",
                "type": "value_error.email",
            },
            {
                "loc": ["body", "age"],
                "msg": "ensure this value is greater than 0",
                "type": "value_error.number.not_gt",
                "ctx": {"limit_value": 0},
            },
        ]

    def test_sanitize_basic_errors(self, sample_validation_errors):
        """Test sanitization of basic validation errors."""
        result = sanitize_validation_errors(sample_validation_errors)

        assert len(result) == 3
        assert result[0]["msg"] == "field required"
        assert result[1]["msg"] == "value is not a valid email address"
        assert result[2]["msg"] == "ensure this value is greater than 0"

    def test_sanitize_file_paths_in_messages(self):
        """Test removal of file paths from error messages."""
        errors = [
            {
                "loc": ["body"],
                "msg": "Error in /home/user/project/src/models/user.py",
                "type": "value_error",
            },
            {
                "loc": ["body"],
                "msg": "Failed to import /usr/lib/python3.11/site-packages/module.py",
                "type": "import_error",
            },
        ]

        result = sanitize_validation_errors(errors)

        assert "[internal path]" in result[0]["msg"]
        assert "/home/user/project/src/models/user.py" not in result[0]["msg"]
        assert "[file]" in result[1]["msg"]
        assert "/usr/lib/python3.11" not in result[1]["msg"]

    @patch.dict(os.environ, {"DEV_MODE": "false"})
    def test_production_mode_removes_sensitive_ctx(self):
        """Test that production mode filters sensitive context."""
        errors = [
            {
                "loc": ["body", "password"],
                "msg": "validation error",
                "type": "value_error",
                "ctx": {
                    "error": "ValueError: Invalid password format",
                    "reason": "Must contain special characters",
                    "class_name": "PasswordValidator",
                    "limit_value": 8,
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # Should remove error, reason, class_name but keep limit_value
        assert "ctx" in result[0]
        assert "error" not in result[0]["ctx"]
        assert "reason" not in result[0]["ctx"]
        assert "class_name" not in result[0]["ctx"]
        assert result[0]["ctx"]["limit_value"] == 8

    @patch.dict(os.environ, {"DEV_MODE": "true"})
    def test_dev_mode_preserves_ctx(self):
        """Test that dev mode preserves context."""
        errors = [
            {
                "loc": ["body"],
                "msg": "validation error",
                "type": "value_error",
                "ctx": {
                    "error": "ValueError: Invalid format",
                    "class_name": "Validator",
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # Dev mode should preserve ctx
        assert "ctx" in result[0]
        assert result[0]["ctx"]["error"] == "ValueError: Invalid format"
        assert result[0]["ctx"]["class_name"] == "Validator"

    @patch.dict(os.environ, {"DEV_MODE": "false"})
    def test_production_mode_removes_empty_ctx(self):
        """Test that empty ctx is removed in production."""
        errors = [
            {
                "loc": ["body"],
                "msg": "validation error",
                "type": "value_error",
                "ctx": {
                    "error": "SomeError",
                    "reason": "Some reason",
                },
            }
        ]

        result = sanitize_validation_errors(errors)

        # All ctx items filtered out, so ctx should be removed
        assert "ctx" not in result[0]

    def test_preserves_original_error_structure(self, sample_validation_errors):
        """Test that original error structure is preserved."""
        result = sanitize_validation_errors(sample_validation_errors)

        # Should have same structure
        assert all("loc" in error for error in result)
        assert all("msg" in error for error in result)
        assert all("type" in error for error in result)

    def test_handles_empty_list(self):
        """Test handling of empty error list."""
        result = sanitize_validation_errors([])
        assert result == []

    def test_does_not_modify_original(self, sample_validation_errors):
        """Test that original errors are not modified."""
        original = sample_validation_errors.copy()
        sanitize_validation_errors(sample_validation_errors)

        assert sample_validation_errors == original

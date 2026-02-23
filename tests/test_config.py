"""Tests for configuration module."""

import tempfile
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from src.config import get_settings, reset_settings


class TestSettings:
    """Test Settings class validation."""

    def test_valid_settings(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test settings load with valid environment variables."""
        # Set required environment variables
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )
        # Explicitly set values to test (pydantic-settings reads .env file directly,
        # so we must set env vars to override any values in .env)
        monkeypatch.setenv("PAUSE_DETECTION_MINUTES", "2")
        monkeypatch.setenv("AUTO_ADD_BOOKS", "true")

        # Reset settings to force reload
        reset_settings()

        # Should not raise any errors
        settings = get_settings()

        assert settings.abs_url == "http://localhost:8080"
        assert settings.bookwyrm_domain == "bookwyrm.example.com"
        assert settings.auto_add_books is True
        assert settings.pause_detection_minutes == 2

    def test_abs_url_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test ABS URL validation."""
        monkeypatch.setenv("ABS_URL", "invalid-url")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()

        with pytest.raises(ValidationError) as exc_info:
            get_settings()

        assert "ABS_URL must start with http://" in str(exc_info.value)

    def test_bookwyrm_domain_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test BookWyrm domain validation."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "https://bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()

        with pytest.raises(ValidationError) as exc_info:
            get_settings()

        assert "should not include http://" in str(exc_info.value)

    def test_encryption_key_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test encryption key validation."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        # Use a 32+ char invalid key that will fail Fernet validation
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "invalid-key-format-but-long-enough-chars-12345"
        )

        reset_settings()

        with pytest.raises(ValidationError) as exc_info:
            get_settings()

        assert "Invalid encryption key format" in str(exc_info.value)

    def test_log_level_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test log level validation."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )
        monkeypatch.setenv("LOG_LEVEL", "INVALID")

        reset_settings()

        with pytest.raises(ValidationError) as exc_info:
            get_settings()

        assert "Invalid log level" in str(exc_info.value)

    def test_bookwyrm_base_url_property(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test bookwyrm_base_url property."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()
        settings = get_settings()

        assert settings.bookwyrm_base_url == "https://bookwyrm.example.com"

    def test_trailing_slash_removal(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test trailing slashes are removed."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080/")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com/")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()
        settings = get_settings()

        assert settings.abs_url == "http://localhost:8080"
        assert settings.bookwyrm_domain == "bookwyrm.example.com"

    def test_numeric_range_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test numeric field range validation."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )
        monkeypatch.setenv("PAUSE_DETECTION_MINUTES", "0")  # Invalid: too low

        reset_settings()

        with pytest.raises(ValidationError):
            get_settings()

    def test_default_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test default values are set correctly."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()
        settings = get_settings()

        assert settings.port == 8000
        assert settings.host == "0.0.0.0"
        assert settings.workers == 1
        assert settings.dev_mode is False
        assert settings.dry_run is False
        assert settings.enable_metrics is True
        assert settings.enable_ntfy is False
        assert settings.enable_webhooks is False

    def test_encryption_key_from_file(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test loading encryption key from file."""
        # Create temporary key file
        key = Fernet.generate_key()
        with tempfile.NamedTemporaryFile(mode="wb", delete=False) as f:
            f.write(key)
            key_file = f.name

        try:
            monkeypatch.setenv("ABS_URL", "http://localhost:8080")
            monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
            monkeypatch.setenv("ENCRYPTION_KEY", "placeholder-key-32-chars-minimum-000")
            monkeypatch.setenv("ENCRYPTION_KEY_FILE", key_file)

            reset_settings()
            settings = get_settings()

            # Should load key from file, not use placeholder
            assert settings.encryption_key == key.decode()
        finally:
            Path(key_file).unlink()

    def test_encryption_key_file_not_found(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test error when encryption key file doesn't exist."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv("ENCRYPTION_KEY", "placeholder-key-32-chars-minimum-000")
        monkeypatch.setenv("ENCRYPTION_KEY_FILE", "/nonexistent/key.file")

        reset_settings()

        with pytest.raises(ValidationError) as exc_info:
            get_settings()

        assert "Encryption key file not found" in str(exc_info.value)

    def test_encryption_key_file_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test error when encryption key file is empty."""
        # Create empty key file
        with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
            key_file = f.name

        try:
            monkeypatch.setenv("ABS_URL", "http://localhost:8080")
            monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
            monkeypatch.setenv("ENCRYPTION_KEY", "placeholder-key-32-chars-minimum-000")
            monkeypatch.setenv("ENCRYPTION_KEY_FILE", key_file)

            reset_settings()

            with pytest.raises(ValidationError) as exc_info:
                get_settings()

            assert "Encryption key file is empty" in str(exc_info.value)
        finally:
            Path(key_file).unlink()

    def test_get_fernet_keys_single(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test get_fernet_keys with only current key."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )

        reset_settings()
        settings = get_settings()
        keys = settings.get_fernet_keys()

        assert len(keys) == 1
        assert keys[0] == b"VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="

    def test_get_fernet_keys_with_legacy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test get_fernet_keys with legacy keys."""
        current_key = Fernet.generate_key().decode()
        legacy_key1 = Fernet.generate_key().decode()
        legacy_key2 = Fernet.generate_key().decode()

        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv("ENCRYPTION_KEY", current_key)
        monkeypatch.setenv("LEGACY_ENCRYPTION_KEYS", f"{legacy_key1},{legacy_key2}")

        reset_settings()
        settings = get_settings()
        keys = settings.get_fernet_keys()

        assert len(keys) == 3
        assert keys[0] == current_key.encode()
        assert keys[1] == legacy_key1.encode()
        assert keys[2] == legacy_key2.encode()

    def test_get_fernet_keys_with_invalid_legacy(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test get_fernet_keys skips invalid legacy keys."""
        current_key = Fernet.generate_key().decode()
        valid_legacy = Fernet.generate_key().decode()
        invalid_legacy = "invalid-key-format"

        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv("ENCRYPTION_KEY", current_key)
        monkeypatch.setenv("LEGACY_ENCRYPTION_KEYS", f"{valid_legacy},{invalid_legacy}")

        reset_settings()
        settings = get_settings()
        keys = settings.get_fernet_keys()

        # Should have current + valid legacy (invalid skipped)
        assert len(keys) == 2
        assert keys[0] == current_key.encode()
        assert keys[1] == valid_legacy.encode()

    def test_get_fernet_keys_empty_legacy_string(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test get_fernet_keys handles empty legacy keys string."""
        monkeypatch.setenv("ABS_URL", "http://localhost:8080")
        monkeypatch.setenv("BOOKWYRM_DOMAIN", "bookwyrm.example.com")
        monkeypatch.setenv(
            "ENCRYPTION_KEY", "VTdip83Lp49sEOf2msBWkCsA8a6WQ0mLceqimkbr_vE="
        )
        monkeypatch.setenv("LEGACY_ENCRYPTION_KEYS", "")

        reset_settings()
        settings = get_settings()
        keys = settings.get_fernet_keys()

        # Should only have current key
        assert len(keys) == 1

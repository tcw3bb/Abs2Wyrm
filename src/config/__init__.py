"""
Configuration module using Pydantic Settings.

Loads configuration from environment variables with validation.
All settings are type-checked and validated at startup.

Module Structure:
- settings.py: Main Settings class with all configuration fields
- validators.py: Field validation functions
- __init__.py: Public API exports (this file)

Usage:
    from src.config import Settings, get_settings

    settings = get_settings()
    print(settings.abs_url)
"""

from typing import Optional

from .settings import Settings

__all__ = ["Settings", "get_settings", "reset_settings"]


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """
    Get the global settings instance.

    Creates the instance on first call, then returns cached instance.
    This ensures settings are loaded only once.

    Returns:
        Settings: The global settings instance
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """
    Reset the global settings instance.

    Useful for testing to force reload from environment.
    """
    global _settings
    _settings = None

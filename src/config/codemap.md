# codemap.md - src/config/

## Responsibility

Central configuration module that loads and validates all application settings from environment variables. Provides type-safe configuration with Pydantic, ensuring all settings are validated at startup before the application runs.

## Design

- **Pydantic Settings**: Uses `pydantic_settings.BaseSettings` for type-safe environment variable loading with automatic validation
- **Separation of concerns**: Field validators extracted to `validators.py`, keeping Settings class focused
- **Singleton pattern**: Global `_settings` instance cached via `get_settings()` for performance
- **Encryption key rotation**: Supports `legacy_encryption_keys` for seamless key migration
- **Validation layers**:
  - Field validators (format, constraints)
  - Model validators (cross-field dependencies like ntfy_topic required when ntfy_enabled)
- **Computed properties**: `bookwyrm_base_url`, `log_level_int`, `get_db_path()`, `get_fernet_keys()`

## Flow

1. Application imports `get_settings()` from `src.config`
2. On first call, `Settings()` constructor loads from `.env` and environment variables
3. Pydantic runs field validators for each setting (URL formats, key validation, etc.)
4. Model validators enforce cross-field constraints
5. Settings instance cached globally; subsequent calls return cached instance
6. `reset_settings()` available for testing to force reload

## Integration

- **Import**: `from src.config import Settings, get_settings`
- **Database**: Settings provides `database_url` for SQLAlchemy connection
- **External APIs**: `abs_url`, `bookwyrm_domain`, `ntfy_*` settings for external service connections
- **Security**: `encryption_key`, `cors_allowed_origins`, `security_headers_enabled`, rate limiting
- **Monitoring**: `ntfy_enabled`, `webhook_url`, `enable_metrics` for observability
- **Utils**: Imports `validate_database_path` from `src.utils.path_validator` for SQLite path validation

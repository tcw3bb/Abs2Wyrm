# Vulture whitelist for known false positives
# See: https://github.com/jendrikseipp/vulture

# FastAPI route handlers (appear unused but are called by framework)
# These are registered via decorators and called by FastAPI
_.create_user
_.get_user
_.update_user
_.delete_user
_.list_users
_.health_check
_.sync_status
_.trigger_sync

# Pydantic model fields (used for validation)
# These appear unused but are accessed by Pydantic for validation
_.username
_.password
_.abs_url
_.bookwyrm_domain
_.is_active

# SQLAlchemy model fields (used by ORM)
# These are accessed via SQLAlchemy's dynamic attribute system
_.id
_.created_at
_.updated_at

# Event handlers (called by framework)
_.on_startup
_.on_shutdown
_.on_progress_update

# CLI entry points (called by scripts)
_.main
_.run

# Test fixtures (used by pytest)
_.db_session
_.client
_.mock_abs_client
_.mock_bookwyrm_client

# FastAPI dependency injection variables (used for auth/authorization)
# These are injected by FastAPI and used for access control checks
_.authorized_user
_.library_id

# Exception handling context manager variables (used by __exit__)
# These are part of the context manager protocol
_.exc_tb
_.exc_val

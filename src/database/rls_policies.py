"""
Row-Level Security (RLS) policies for PostgreSQL.

Defines security policies to ensure users can only access their own data.
These policies are enforced at the database level for defense in depth.

Note: RLS is PostgreSQL-specific and not supported by SQLite.
For SQLite deployments, application-level filtering must be used instead.
"""

# SQL statements to enable RLS on tables
ENABLE_RLS_STATEMENTS = [
    "ALTER TABLE users ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE book_mappings ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE sync_states ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE sync_logs ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE failed_syncs ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;",
    "ALTER TABLE book_create_requests ENABLE ROW LEVEL SECURITY;",
]

# SQL statements to create RLS policies
CREATE_POLICY_STATEMENTS = [
    # Users table: Users can only see/modify their own record
    """
    CREATE POLICY user_isolation_policy ON users
        FOR ALL
        USING (id = current_setting('app.current_user_id', true)::integer);
    """,
    # Book mappings: Users can only see their own mappings
    """
    CREATE POLICY mapping_isolation_policy ON book_mappings
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Sync state: Users can only see their own sync state
    """
    CREATE POLICY sync_state_isolation_policy ON sync_states
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Sync logs: Users can only see their own sync logs
    """
    CREATE POLICY sync_log_isolation_policy ON sync_logs
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Failed syncs: Users can only see their own failed syncs
    """
    CREATE POLICY failed_sync_isolation_policy ON failed_syncs
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Audit logs: Users can only see their own audit logs
    # Note: Admin users should have separate policy to see all logs
    """
    CREATE POLICY audit_log_isolation_policy ON audit_logs
        FOR SELECT
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
    # Book create requests: Users can only see their own requests
    """
    CREATE POLICY book_create_request_isolation_policy ON book_create_requests
        FOR ALL
        USING (user_id = current_setting('app.current_user_id', true)::integer);
    """,
]

# SQL statements to create admin policies (optional, for future admin role)
CREATE_ADMIN_POLICY_STATEMENTS = [
    # Admin users can see all data (example for future implementation)
    """
    CREATE POLICY admin_access_policy ON users
        FOR ALL
        USING (
            current_setting('app.is_admin', true)::boolean = true
            OR id = current_setting('app.current_user_id', true)::integer
        );
    """,
    # Admin can see all mappings
    """
    CREATE POLICY admin_mapping_policy ON book_mappings
        FOR ALL
        USING (
            current_setting('app.is_admin', true)::boolean = true
            OR user_id = current_setting('app.current_user_id', true)::integer
        );
    """,
    # Admin can see all audit logs
    """
    CREATE POLICY admin_audit_policy ON audit_logs
        FOR SELECT
        USING (current_setting('app.is_admin', true)::boolean = true);
    """,
]

# SQL statements to drop RLS policies (for rollback)
DROP_POLICY_STATEMENTS = [
    "DROP POLICY IF EXISTS user_isolation_policy ON users;",
    "DROP POLICY IF EXISTS mapping_isolation_policy ON book_mappings;",
    "DROP POLICY IF EXISTS sync_state_isolation_policy ON sync_states;",
    "DROP POLICY IF EXISTS sync_log_isolation_policy ON sync_logs;",
    "DROP POLICY IF EXISTS failed_sync_isolation_policy ON failed_syncs;",
    "DROP POLICY IF EXISTS audit_log_isolation_policy ON audit_logs;",
    "DROP POLICY IF EXISTS admin_access_policy ON users;",
    "DROP POLICY IF EXISTS admin_mapping_policy ON book_mappings;",
    "DROP POLICY IF EXISTS admin_audit_policy ON audit_logs;",
    "DROP POLICY IF EXISTS book_create_request_isolation_policy ON book_create_requests;",
]

# SQL statements to disable RLS (for rollback)
DISABLE_RLS_STATEMENTS = [
    "ALTER TABLE users DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE book_mappings DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE sync_states DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE sync_logs DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE failed_syncs DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY;",
    "ALTER TABLE book_create_requests DISABLE ROW LEVEL SECURITY;",
]


def get_enable_rls_sql() -> list[str]:
    """
    Get SQL statements to enable RLS on all tables.

    Returns:
        List of SQL statements.
    """
    return ENABLE_RLS_STATEMENTS


def get_create_policy_sql(include_admin: bool = False) -> list[str]:
    """
    Get SQL statements to create RLS policies.

    Args:
        include_admin: Include admin policies (default: False).

    Returns:
        List of SQL statements.
    """
    statements = CREATE_POLICY_STATEMENTS.copy()
    if include_admin:
        statements.extend(CREATE_ADMIN_POLICY_STATEMENTS)
    return statements


def get_drop_policy_sql() -> list[str]:
    """
    Get SQL statements to drop RLS policies.

    Returns:
        List of SQL statements.
    """
    return DROP_POLICY_STATEMENTS


def get_disable_rls_sql() -> list[str]:
    """
    Get SQL statements to disable RLS.

    Returns:
        List of SQL statements.
    """
    return DISABLE_RLS_STATEMENTS


def is_rls_supported(database_url: str) -> bool:
    """
    Check if database supports Row-Level Security.

    RLS is PostgreSQL-specific. SQLite does not support RLS.

    Args:
        database_url: Database URL.

    Returns:
        True if RLS is supported, False otherwise.
    """
    return "postgresql" in database_url.lower()


# Usage instructions for session variable
SESSION_VARIABLE_USAGE = """
To use RLS policies, set the session variable before executing queries:

Python (SQLAlchemy):
    await session.execute(
        text("SET LOCAL app.current_user_id = :user_id"),
        {"user_id": current_user_id}
    )

Python (asyncpg):
    await conn.execute(
        "SET LOCAL app.current_user_id = $1",
        current_user_id
    )

PostgreSQL (SQL):
    SET LOCAL app.current_user_id = 123;

For admin access:
    SET LOCAL app.is_admin = true;

Note: Use 'SET LOCAL' within transactions to ensure the setting
      only applies to the current transaction and doesn't leak
      to other connections in the pool.
"""

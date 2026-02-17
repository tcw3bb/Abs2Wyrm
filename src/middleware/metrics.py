"""
Prometheus metrics for monitoring security events and application health.

Exposes metrics for authentication, API requests, security events,
and system health for monitoring and alerting.
"""

from prometheus_client import Counter, Gauge, Histogram, Info

# Security events counter
security_events = Counter(
    "security_events_total",
    "Total number of security events",
    ["type", "severity"],
)

# Authentication attempts counter
auth_attempts = Counter(
    "auth_attempts_total",
    "Total number of authentication attempts",
    ["status", "method"],
)

# API request duration histogram
api_request_duration = Histogram(
    "api_request_duration_seconds",
    "API request duration in seconds",
    ["method", "endpoint", "status_code"],
)

# API request counter
api_requests_total = Counter(
    "api_requests_total",
    "Total number of API requests",
    ["method", "endpoint", "status_code"],
)

# Database query duration histogram
db_query_duration = Histogram(
    "db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation"],
)

# Active database connections gauge
db_connections_active = Gauge(
    "db_connections_active",
    "Number of active database connections",
)

# Sync operations counter
sync_operations = Counter(
    "sync_operations_total",
    "Total number of sync operations",
    ["status", "action"],
)

# Failed sync operations counter
failed_syncs = Counter(
    "failed_syncs_total",
    "Total number of failed sync operations",
    ["error_type"],
)

# Rate limit hits counter
rate_limit_hits = Counter(
    "rate_limit_hits_total",
    "Total number of rate limit hits",
    ["endpoint", "user_type"],
)

# CSRF validation failures counter
csrf_failures = Counter(
    "csrf_validation_failures_total",
    "Total number of CSRF validation failures",
    ["endpoint"],
)

# SSRF blocked attempts counter
ssrf_blocked = Counter(
    "ssrf_blocked_attempts_total",
    "Total number of blocked SSRF attempts",
    ["url_type"],
)

# Encryption operations counter
encryption_operations = Counter(
    "encryption_operations_total",
    "Total number of encryption/decryption operations",
    ["operation", "status"],
)

# Circuit breaker state gauge
circuit_breaker_state = Gauge(
    "circuit_breaker_state",
    "Circuit breaker state (0=closed, 1=open, 2=half-open)",
    ["service"],
)

# Active users gauge
active_users = Gauge(
    "active_users",
    "Number of active users",
)

# Session count gauge
active_sessions = Gauge(
    "active_sessions",
    "Number of active sessions",
)

# Audit log entries counter
audit_log_entries = Counter(
    "audit_log_entries_total",
    "Total number of audit log entries",
    ["action", "resource_type", "status"],
)

# Application info
app_info = Info(
    "app",
    "Application information",
)


def record_security_event(event_type: str, severity: str = "medium") -> None:
    """
    Record a security event.

    Args:
        event_type: Type of security event (e.g., 'ssrf_blocked', 'csrf_failed').
        severity: Severity level ('low', 'medium', 'high', 'critical').

    Example:
        >>> record_security_event("ssrf_blocked", "high")
    """
    security_events.labels(type=event_type, severity=severity).inc()


def record_auth_attempt(success: bool, method: str = "password") -> None:
    """
    Record an authentication attempt.

    Args:
        success: Whether authentication succeeded.
        method: Authentication method ('password', 'api_key', 'token').

    Example:
        >>> record_auth_attempt(success=True, method="password")
    """
    status = "success" if success else "failure"
    auth_attempts.labels(status=status, method=method).inc()


def record_api_request(
    method: str,
    endpoint: str,
    status_code: int,
    duration: float,
) -> None:
    """
    Record an API request.

    Args:
        method: HTTP method (GET, POST, etc.).
        endpoint: API endpoint path.
        status_code: HTTP status code.
        duration: Request duration in seconds.

    Example:
        >>> record_api_request("GET", "/api/users", 200, 0.123)
    """
    api_requests_total.labels(
        method=method,
        endpoint=endpoint,
        status_code=status_code,
    ).inc()

    api_request_duration.labels(
        method=method,
        endpoint=endpoint,
        status_code=status_code,
    ).observe(duration)


def record_sync_operation(status: str, action: str) -> None:
    """
    Record a sync operation.

    Args:
        status: Operation status ('success', 'failure', 'skipped').
        action: Sync action ('progress_update', 'start_reading', 'finish_reading').

    Example:
        >>> record_sync_operation("success", "progress_update")
    """
    sync_operations.labels(status=status, action=action).inc()


def record_failed_sync(error_type: str) -> None:
    """
    Record a failed sync operation.

    Args:
        error_type: Type of error (e.g., 'connection_error', 'auth_error').

    Example:
        >>> record_failed_sync("connection_error")
    """
    failed_syncs.labels(error_type=error_type).inc()


def record_rate_limit_hit(endpoint: str, user_type: str = "anonymous") -> None:
    """
    Record a rate limit hit.

    Args:
        endpoint: API endpoint that was rate limited.
        user_type: Type of user ('anonymous', 'authenticated', 'admin').

    Example:
        >>> record_rate_limit_hit("/api/users", "anonymous")
    """
    rate_limit_hits.labels(endpoint=endpoint, user_type=user_type).inc()


def record_csrf_failure(endpoint: str) -> None:
    """
    Record a CSRF validation failure.

    Args:
        endpoint: API endpoint where CSRF failed.

    Example:
        >>> record_csrf_failure("/api/mappings")
    """
    csrf_failures.labels(endpoint=endpoint).inc()


def record_ssrf_blocked(url_type: str) -> None:
    """
    Record a blocked SSRF attempt.

    Args:
        url_type: Type of blocked URL ('private_ip', 'localhost', 'metadata').

    Example:
        >>> record_ssrf_blocked("private_ip")
    """
    ssrf_blocked.labels(url_type=url_type).inc()


def record_encryption_operation(operation: str, success: bool) -> None:
    """
    Record an encryption/decryption operation.

    Args:
        operation: Operation type ('encrypt', 'decrypt').
        success: Whether operation succeeded.

    Example:
        >>> record_encryption_operation("encrypt", True)
    """
    status = "success" if success else "failure"
    encryption_operations.labels(operation=operation, status=status).inc()


def set_circuit_breaker_state(service: str, state: str) -> None:
    """
    Set circuit breaker state.

    Args:
        service: Service name (e.g., 'bookwyrm', 'audiobookshelf').
        state: Circuit breaker state ('closed', 'open', 'half_open').

    Example:
        >>> set_circuit_breaker_state("bookwyrm", "open")
    """
    state_mapping = {"closed": 0, "open": 1, "half_open": 2}
    state_value = state_mapping.get(state, 0)
    circuit_breaker_state.labels(service=service).set(state_value)


def update_active_users(count: int) -> None:
    """
    Update active users gauge.

    Args:
        count: Number of active users.

    Example:
        >>> update_active_users(42)
    """
    active_users.set(count)


def update_active_sessions(count: int) -> None:
    """
    Update active sessions gauge.

    Args:
        count: Number of active sessions.

    Example:
        >>> update_active_sessions(15)
    """
    active_sessions.set(count)


def record_audit_log(action: str, resource_type: str, status: str) -> None:
    """
    Record an audit log entry.

    Args:
        action: Action performed (e.g., 'user.created', 'mapping.deleted').
        resource_type: Type of resource (e.g., 'user', 'mapping').
        status: Status ('success', 'failure', 'error').

    Example:
        >>> record_audit_log("user.login", "user", "success")
    """
    audit_log_entries.labels(
        action=action,
        resource_type=resource_type,
        status=status,
    ).inc()


def set_app_info(version: str, environment: str = "production") -> None:
    """
    Set application information.

    Args:
        version: Application version.
        environment: Environment name (e.g., 'production', 'staging', 'development').

    Example:
        >>> set_app_info("0.1.0", "production")
    """
    app_info.info(
        {
            "version": version,
            "environment": environment,
        }
    )

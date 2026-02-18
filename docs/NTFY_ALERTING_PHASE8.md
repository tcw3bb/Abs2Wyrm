# ntfy Alert Integration - Phase 8

## Overview

Comprehensive alerting system using [ntfy.sh](https://ntfy.sh) for operational notifications. Provides real-time alerts for authentication failures, sync errors, connection timeouts, and security events.

## Features

- **Operational Alerts**: Authentication failures, sync errors, connection timeouts
- **Security Events**: Unauthorized access attempts, suspicious activity
- **Service Status**: Startup/shutdown notifications
- **Threshold Monitoring**: Configurable thresholds for alert triggers
- **Rate Limiting**: Prevents alert spam (10 alerts/type/hour default)
- **Retry Logic**: Exponential backoff for failed alert deliveries
- **Graceful Degradation**: Continues logging even if ntfy is down
- **Self-hosted Support**: Works with ntfy.sh or self-hosted ntfy instances

## Configuration

### Environment Variables

Add to your `.env` file:

```env
# Enable ntfy alerts
NTFY_ENABLED=true

# ntfy server URL (default: https://ntfy.sh)
NTFY_SERVER_URL=https://ntfy.sh

# Topic name (REQUIRED) - choose a unique, hard-to-guess name
NTFY_TOPIC=abs2wyrm-alerts-xyz123

# Optional: Authentication token for protected topics
NTFY_TOKEN=tk_yourtoken

# Default priority: default, min, low, high, urgent
NTFY_PRIORITY=default

# Alert thresholds
ALERT_AUTH_FAILURES_THRESHOLD=5
ALERT_SYNC_FAILURES_THRESHOLD=3
ALERT_CONNECTION_TIMEOUT_MINUTES=30
```

### Configuration Validation

The system validates configuration at startup:
- If `NTFY_ENABLED=true`, `NTFY_TOPIC` must be non-empty
- `NTFY_PRIORITY` must be one of: `default`, `min`, `low`, `high`, `urgent`
- All thresholds must be positive integers
- `NTFY_SERVER_URL` must be a valid HTTP/HTTPS URL

## Usage

### In Application Code

```python
from src.utils.alerting import get_alerter, AlertLevel

# Get global alerter instance
alerter = get_alerter()

# Send custom alert
await alerter.send_alert(
    title="Custom Alert",
    message="Something important happened",
    level=AlertLevel.WARNING,
    tags=["custom", "important"],
)

# Authentication failure
await alerter.alert_auth_failure(
    username="john.doe",
    reason="Invalid password",
)

# Sync failure
await alerter.alert_sync_failure(
    user_id=123,
    book_title="The Great Gatsby",
    error="Connection timeout",
)

# Connection failure
await alerter.alert_connection_failure(
    service="Audiobookshelf",
    duration_minutes=45,
    details="Connection timeout after 30s",
)

# Security event
await alerter.alert_security_event(
    event="Unauthorized Access Attempt",
    details="IP 192.168.1.100 attempted admin endpoint without token",
)

# Threshold exceeded
await alerter.alert_threshold_exceeded(
    metric_name="Consecutive Auth Failures",
    current_value=10,
    threshold=5,
    details="User 'john.doe' has failed authentication 10 times",
)
```

### Initialization

The alerter must be initialized at application startup:

```python
from src.utils.alerting import init_alerter, cleanup_alerter
from src.config.settings import Settings

settings = Settings()
alerter = init_alerter(settings)

# Send startup alert
await alerter.alert_service_started()

# ... application runs ...

# Cleanup on shutdown
await cleanup_alerter()
```

## Alert Levels

| Level | ntfy Priority | Use Case |
|-------|--------------|----------|
| `INFO` | `default` | Service started, informational events |
| `WARNING` | `high` | Auth failures, sync errors, threshold exceeded |
| `CRITICAL` | `urgent` | Service down, security events, prolonged outages |

## Rate Limiting

To prevent alert spam, the system limits alerts to **10 per alert type per hour** by default. Rate-limited alerts are logged but not sent to ntfy.

Each alert type has a unique key (e.g., `auth_failure_john.doe`, `sync_failure_123`) to prevent duplicate alerts for the same user/resource.

## Retry Behavior

Failed alerts are retried up to 3 times with exponential backoff:
- Attempt 1: Immediate
- Attempt 2: Wait 1 second
- Attempt 3: Wait 2 seconds

Client errors (4xx) are not retried. Server errors (5xx) and timeouts are retried.

## Security Best Practices

1. **Choose unique topic names**: Don't use predictable topics like `abs2wyrm-alerts`
2. **Use authentication tokens**: Generate a token at [ntfy.sh/account](https://ntfy.sh/account)
3. **Self-host for sensitive data**: Run your own ntfy server for production
4. **Monitor alert volume**: High alert volume may indicate underlying issues

## Self-Hosted ntfy

To use a self-hosted ntfy instance:

```env
NTFY_ENABLED=true
NTFY_SERVER_URL=https://ntfy.your-domain.com
NTFY_TOPIC=abs2wyrm-alerts
NTFY_TOKEN=tk_yourtoken
```

See [ntfy.sh documentation](https://docs.ntfy.sh/install/) for installation instructions.

## Integration Points

The alerting system is designed to integrate with:

1. **Authentication Middleware** (`src/auth/middleware.py`)
   - Alert on repeated authentication failures
   - Track failures per user

2. **BookWyrm Session Manager** (`src/bookwyrm/session.py`)
   - Alert on session expiration issues
   - Alert on CSRF errors

3. **Sync Service** (`src/sync/progress_syncer.py`)
   - Alert on repeated sync failures
   - Alert on connection timeouts

4. **API Clients** (`src/audiobookshelf/client.py`, `src/bookwyrm/client.py`)
   - Alert on prolonged connection failures
   - Alert on service unavailability

## Testing

### Manual Testing

```bash
# Set environment variables
export NTFY_ENABLED=true
export NTFY_SERVER_URL=https://ntfy.sh
export NTFY_TOPIC=test-topic-$(date +%s)
export NTFY_PRIORITY=default

# Subscribe to topic on your phone:
# 1. Install ntfy app (iOS/Android)
# 2. Subscribe to your topic
# 3. Run test script

# Test alert
python3 -c "
import asyncio
from src.config.settings import Settings
from src.utils.alerting import init_alerter, AlertLevel

async def test():
    settings = Settings()
    alerter = init_alerter(settings)

    success = await alerter.send_alert(
        title='Test Alert',
        message='This is a test alert from Abs2Wyrm',
        level=AlertLevel.INFO,
        tags=['test']
    )

    print(f'Alert sent: {success}')
    await alerter.close()

asyncio.run(test())
"
```

### Unit Testing

```python
import pytest
from src.utils.alerting import Alerter, AlertLevel, RateLimitTracker

@pytest.mark.asyncio
async def test_alerter_disabled():
    """Test alerter when ntfy is disabled."""
    settings = Settings(ntfy_enabled=False)
    alerter = Alerter(settings)

    success = await alerter.send_alert("Test", "Message")
    assert success is False  # Should return False when disabled

@pytest.mark.asyncio
async def test_rate_limiting():
    """Test rate limiting prevents spam."""
    tracker = RateLimitTracker(max_alerts_per_hour=2)

    # First two should pass
    assert await tracker.check_rate_limit("test") is True
    assert await tracker.check_rate_limit("test") is True

    # Third should be rate limited
    assert await tracker.check_rate_limit("test") is False
```

## Monitoring

All alerts are logged locally even if ntfy is disabled or fails:

```
2024-02-17 10:30:15 - src.utils.alerting - WARNING - ALERT [WARNING] Authentication Failure: BookWyrm: User 'john.doe' failed to authenticate: Invalid password
```

Monitor logs for:
- High rate of alerts (may indicate underlying issues)
- Failed alert deliveries (check ntfy service health)
- Rate limit warnings (adjust thresholds if legitimate)

## Troubleshooting

### Alerts not being sent

1. Check `NTFY_ENABLED=true` in `.env`
2. Verify `NTFY_TOPIC` is set and non-empty
3. Check `NTFY_SERVER_URL` is accessible from your server
4. Verify network connectivity to ntfy.sh
5. Check logs for error messages

### Rate limiting

If alerts are being rate limited:
1. Check if alert volume is legitimate
2. Increase rate limit in `Alerter` initialization:
   ```python
   alerter = Alerter(settings, rate_limit_per_hour=20)
   ```

### Missing alerts

1. Check rate limiting (look for "Rate limit exceeded" in logs)
2. Verify ntfy subscription is active
3. Check ntfy app notification settings
4. Test with manual alert (see Testing section)

## Future Enhancements

Potential improvements for future phases:

- [ ] Alert aggregation (batch similar alerts)
- [ ] Alert scheduling (quiet hours)
- [ ] Multiple notification channels (Slack, Discord, email)
- [ ] Alert acknowledgment tracking
- [ ] Dashboard for alert history
- [ ] Alert templates for common scenarios
- [ ] Configurable rate limits per alert type
- [ ] Alert routing based on severity

## Architecture

### Components

```
src/utils/alerting.py
├── AlertLevel (Enum)
│   ├── INFO → "default"
│   ├── WARNING → "high"
│   └── CRITICAL → "urgent"
├── RateLimitTracker
│   └── check_rate_limit(alert_key) → bool
├── Alerter
│   ├── send_alert(title, message, level, tags)
│   ├── alert_auth_failure(username, reason)
│   ├── alert_sync_failure(user_id, book_title, error)
│   ├── alert_connection_failure(service, duration_minutes)
│   ├── alert_security_event(event, details)
│   └── alert_threshold_exceeded(metric, value, threshold)
└── Global Functions
    ├── init_alerter(settings) → Alerter
    ├── get_alerter() → Alerter
    └── cleanup_alerter()
```

### Design Principles

1. **Fail-safe**: Always log alerts, even if ntfy fails
2. **Non-blocking**: Async operations don't block main thread
3. **Rate-limited**: Prevent alert spam
4. **Resilient**: Retry logic with exponential backoff
5. **Validated**: Configuration validation at startup
6. **Typed**: Full type hints for IDE support

## References

- [ntfy.sh Documentation](https://docs.ntfy.sh/)
- [ntfy.sh API Reference](https://docs.ntfy.sh/publish/)
- [Abs2Wyrm Architecture](./ARCHITECTURE.md)
- [Configuration Guide](./CONFIGURATION.md)

## Support

For issues or questions:
1. Check logs for error messages
2. Review ntfy.sh documentation
3. Test with manual alert
4. Open GitHub issue with logs and configuration (redact sensitive data)

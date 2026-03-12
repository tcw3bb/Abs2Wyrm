# API Module Codemap

## Responsibility

Provides REST API endpoints for the Abs2Wyrm application, enabling:
- User account management (CRUD with encrypted credentials)
- Book mapping management between Audiobookshelf and BookWyrm
- Dashboard analytics (stats, sync history, error tracking)
- Book create approval workflow (nt)
fy-powered- Book utilities (unmatched books, BookWyrm search)
- Health checks and monitoring (Prometheus metrics)

## Design

**Architecture Patterns:**
- **Router-per-feature**: Each domain has its own FastAPI router
- **Dependency injection**: Database sessions, auth, and clients injected via FastAPI `Depends`
- **Separation of concerns**: Query builders (`dashboard_queries.py`) and serializers (`dashboard_serializers.py`) decoupled from endpoints
- **Rate limiting**: All endpoints protected by `@limiter.limit()` middleware
- **Error handling**: `@handle_db_errors` decorator provides consistent error responses

**Key Abstractions:**
- `require_user_access()`: FastAPI dependency ensuring users access only their own data (admin bypass)
- `encrypt_user_passwords()`: Consolidates credential encryption logic
- `get_user_or_404()`: Retrieves user or raises HTTP 404
- Query builder functions return SQLAlchemy select statements

**Authentication:**
- JWT-based via `get_current_user`
- API key support via `verify_api_key`
- Scope-based authorization via `require_scope("admin")`

## Flow

```
HTTP Request
    │
    ▼
FastAPI Router (route matching)
    │
    ▼
Rate Limiter Middleware (@limiter.limit)
    │
    ▼
Authentication (get_current_user / require_scope)
    │
    ▼
Authorization (require_user_access)
    │
    ▼
Endpoint Handler
    │
    ├──► Database (SQLAlchemy AsyncSession)
    ├──► External APIs (AudiobookshelfClient, BookWyrmClient)
    └──► Services (BookCreateRequestService, etc.)
    │
    ▼
Serialization (Pydantic response_model)
    │
    ▼
HTTP Response
```

**Data Flow Examples:**
1. **Create mapping**: POST /api/users/{id}/mappings -> validate -> check duplicate -> insert -> return MappingResponse
2. **Dashboard stats**: GET /api/dashboard/stats -> execute aggregated queries -> serialize to DashboardStats
3. **Book create workflow**: POST -> create pending request -> send ntfy alert -> approve/reject tokens -> background execution

## Integration

**Upstream (incoming requests):**
- Clients: Web frontends, mobile apps, external systems
- Authentication: JWT tokens, API keys

**Downstream (dependencies):**
- `src.database.models`: User, BookMapping, SyncLog, FailedSync, BookCreateRequest
- `src.database.session`: get_db AsyncSession dependency
- `src.auth.dependencies`: get_current_user, require_scope, verify_api_key
- `src.audiobookshelf.client`: AudiobookshelfClient
- `src.bookwyrm.client`: BookWyrmClient
- `src.services.*`: Business logic services
- `src.middleware.rate_limit`: Rate limiting decorator

**Exports (via __init__.py):**
- Routers: book_create_router, book_utils_router, dashboard_router, health_router, mappings_router, users_router
- Helpers: handle_db_errors

**External Integrations:**
- **Audiobookshelf**: Library items, cover images
- **BookWyrm**: Book search, creation, shelf management
- **ntfy**: Notification service for approval workflow
- **Prometheus**: Metrics endpoint at /metrics

# Schemas Module Codemap

## Responsibility

This module provides Pydantic data validation schemas for all API request/response cycles. It enforces input validation rules, serialization patterns, and ensures type safety across the FastAPI endpoints. The schemas handle user management, dashboard analytics, and book mapping operations between Audiobookshelf and BookWyrm systems.

## Design

**Pattern: Pydantic Models with Validation**

The module uses Pydantic BaseModel classes with several key patterns:

- **Field Constraints**: Uses `Field()` with `min_length`, `max_length`, `ge`, `le`, `gt` for validation
- **Field Validators**: Custom validators for password strength checking via `src/utils/password_validator.py`
- **Model Validators**: Cross-field validation (e.g., requiring either `abs_password` or `abs_api_key`)
- **ORM Compatibility**: `from_attributes=True` enables serialization from SQLAlchemy models
- **JSON Schema Examples**: `json_schema_extra` provides OpenAPI documentation examples

**Key Abstractions:**

| File | Purpose |
|------|---------|
| `users.py` | User registration, updates, and response schemas |
| `dashboard.py` | Stats, sync logs, errors, and user activity schemas |
| `mappings.py` | Book mapping CRUD and BookWyrm search schemas |

## Flow

```
API Request → FastAPI Route → Pydantic Schema Validation → Route Handler → Database
                    ↓
            ValidationError (400)
                    ↓
Database Model → Pydantic Schema → JSON Response
```

1. **Request Validation**: Incoming requests are parsed through create/update schemas (e.g., `UserCreateRequest`)
2. **Validation Execution**: Field validators check constraints (password strength, required fields)
3. **Model Validation**: Model validators enforce business rules (e.g., auth method selection)
4. **Response Serialization**: Response schemas convert database models to JSON with `from_attributes=True`

## Integration

**Upstream (Data In)**:
- `src/utils/password_validator.py` - Password strength validation
- FastAPI routes in `src/routes/` - Consume these schemas for request/response models

**Downstream (Data Out)**:
- SQLAlchemy models in `src/database/models.py` - Schemas serialize from ORM objects
- OpenAPI/Swagger documentation - Auto-generated from schema metadata

**Exports** (via `__init__.py`):
- `UserCreateRequest`, `UserUpdateRequest`, `UserResponse`

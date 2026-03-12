# user_config_pkg

## Responsibility

Manages per-user synchronization settings with in-memory caching for performance optimization. Provides a `UserConfig` Pydantic model to represent user preferences (auto-add books, pause detection threshold, min progress change) and a `UserConfigManager` class to fetch, update, and cache these settings.

## Design

- **Pydantic Model**: `UserConfig` uses `BaseModel` with field validation (`gt`, `ge`, `le` constraints) and alias mapping (`user_id` <- `id`)
- **In-Memory Cache**: Simple `dict[int, UserConfig]` for caching user configs, avoiding repeated DB queries
- **Cache-Aside Pattern**: Check cache first, fetch from DB on miss, store in cache for subsequent reads
- **Cache Invalidation**: Explicit `invalidate_cache()` called after updates; cache cleared entirely via `clear_cache()`

## Flow

1. `get_config(user_id, session)` - Check `_cache[user_id]`; if miss, query DB via SQLAlchemy `select(User)`, validate with `model_validate()`, store in cache, return config
2. `update_config(user_id, session, **kwargs)` - Fetch user from DB, update fields, commit, invalidate cache, return fresh config (re-cached on next `get_config`)
3. Helper methods (`get_pause_threshold`, `get_min_progress_change`, `should_auto_add_books`) read directly from cache; require `get_config()` to be called first

## Integration

- **Database**: Queries `src.database.models.User` table for user records
- **Sync Service**: Used by sync workers to determine per-user sync behavior (pause detection timing, auto-add, progress thresholds)
- **Exports**: Public API via `__init__.py` exposing `UserConfig` and `UserConfigManager`

# Feature Plan: BookWyrm `/create-book` with ntfy ChatOps Approval

## Goal

Add a safe, headless workflow for creating missing books in BookWyrm.
When matching fails, queue a pending request and require explicit approve/reject via ntfy links.

## Deployment Assumptions

- ntfy endpoint: `https://ntfy.webbs.page/myserver`
- service callback base URL: `http://192.168.0.175:8000`
- service runs headless in Docker

## Safety Principles

- feature disabled by default
- no raw approval token storage
- signed, expiring, one-time action tokens
- GET = confirmation only, POST = state change
- clear audit/log trail for request lifecycle

## Scope (Phase 1)

### In scope

- pending request model and migration
- token utility (HMAC + expiry + hash)
- service lifecycle methods (pending, approve/reject, executing/executed/failed)
- API endpoints for request creation and approve/reject actions
- ntfy approval notifications
- mapping fallback to queue request when no match is found

### Out of scope (next phase)

- actual BookWyrm `/create-book` execution worker path
- full test suite for new endpoints/services
- daily quota enforcement and richer operations dashboard

## Config Additions

- `ENABLE_BOOK_CREATE=false`
- `BOOK_CREATE_APPROVAL_MODE=none|ntfy`
- `BOOK_CREATE_APPROVAL_TTL_MINUTES=15`
- `BOOK_CREATE_MAX_PER_DAY=3`
- `PUBLIC_BASE_URL=http://192.168.0.175:8000`
- `BOOK_CREATE_APPROVAL_SECRET=<hmac-secret>`

Reuse existing ntfy settings:

- `NTFY_ENABLED`
- `NTFY_SERVER_URL`
- `NTFY_TOPIC`
- `NTFY_TOKEN`
- `NTFY_PRIORITY`

## Data Model

Table: `book_create_requests`

- `id`, `user_id`, `abs_library_item_id`
- `status` (`pending|approved|rejected|expired|executing|executed|failed`)
- `payload_json`, `risk_reason`
- `idempotency_key` (unique)
- `token_hash`, `token_expires_at`, `token_used_at`
- `approved_at`, `rejected_at`, `executed_at`
- `bookwyrm_book_id`, `error_message`
- `created_at`, `updated_at`

Indexes:

- `(user_id, status)`
- `abs_library_item_id`
- `token_expires_at`
- `token_hash`

## API Contract

### Authenticated request creation

- `POST /api/users/{user_id}/book-create-requests`

Creates pending request + sends ntfy link pair (approve/reject) when not deduped.

### Public approval actions

- `GET /api/book-create/approve/{request_id}?token=...`
- `POST /api/book-create/approve/{request_id}`
- `GET /api/book-create/reject/{request_id}?token=...`
- `POST /api/book-create/reject/{request_id}`

GET endpoints render confirmation page; POST endpoints apply transition.

## Token Model

Token payload includes:

- version
- request_id
- user_id
- action (`approve` or `reject`)
- expiry timestamp
- nonce
- HMAC signature

Storage rules:

- raw tokens are never stored
- store hash of approve token for strict one-time enforcement
- reject tokens validated by signature/claims/expiry and token_used_at guard

## Integration Points

- `src/sync/mapping_manager.py`
  - on no-match: queue pending request + send ntfy approval notification
- `src/api/book_create.py`
  - create request + approve/reject GET/POST endpoints
- `src/services/book_create_requests.py`
  - lifecycle operations and token verification
- `src/utils/approval_tokens.py`
  - token generation/hash/verification helpers
- `src/lifecycle.py`
  - alerter init/cleanup for notifications

## State Machine

- `pending -> approved`
- `pending -> rejected`
- `pending/approved -> expired`
- `approved -> executing -> executed`
- `approved/executing -> failed`

## Testing Plan

- unit: token generation/verification/expiry/replay
- unit: request service transitions + dedupe
- API: approve/reject happy-path and invalid/expired/reused token paths
- integration: unmatched book -> pending request -> approved path

## Rollout Plan

1. deploy with feature disabled
2. enable in ntfy mode with low limits
3. run canary with known test title
4. monitor logs/alerts
5. enable broader usage after validation

## Documentation / Process

- update `MASTER_TODO.md` as work progresses
- record implementation state in `TROUBLESHOOT.md`

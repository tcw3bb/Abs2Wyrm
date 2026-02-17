# Plan Review & Corrections Summary

**Date**: February 8, 2026  
**Reviewed By**: AI Code Assistant  
**Status**: Complete - Ready for Implementation

---

## 📋 What Was Done

### 1. Archived Original Plan
- ✅ Moved `RESEARCH_AND_PLAN.md` to `old/` folder
- ✅ Preserved original work for reference

### 2. Created Master Documents

**New document structure** (no "corrected" or "updated" prefixes):

| Document | Purpose | Size |
|----------|---------|------|
| **README.md** | Project overview, quick start, roadmap | 7.1 KB |
| **MASTER_TODO.md** | Complete task list with checkboxes | 13.2 KB |
| **RESEARCH.md** | Research findings on all platforms | 13.2 KB |
| **ARCHITECTURE.md** | System design, data flow, schemas | 18.2 KB |
| **IMPLEMENTATION.md** | AI agent implementation guide | 26.3 KB |
| **AGENTS.md** | Coding guidelines (existing) | 6.0 KB |

---

## 🔍 Critical Corrections Made

### Issue 1: BookWyrm Authentication Approach ❌→✅

**Original Plan (WRONG)**:
```python
# Assumed ActivityPub HTTP signatures for user actions
activity = create_activitypub_comment(...)
signed = sign_with_rsa_private_key(activity)
post_to_inbox(signed)
```

**Corrected Approach (RIGHT)**:
```python
# Use Django session-based authentication
session = requests.Session()
session.get('/login')  # Get CSRF token
session.post('/login', data={
    'username': username,
    'password': password,
    'csrfmiddlewaretoken': csrf_token
})
# Now use session with CSRF tokens for all actions
session.post('/reading-status/start', data={
    'book': book_id,
    'csrfmiddlewaretoken': csrf_token
})
```

**Why This Matters**:
- ActivityPub HTTP signatures are for **server-to-server** federation
- BookWyrm's user-facing endpoints use **Django forms** with CSRF protection
- Original plan would have failed completely
- Entire Phase 3 & 4 needed rewriting

---

### Issue 2: Multi-User Database Schema ❌→✅

**Original Schema (Limited)**:
```sql
CREATE TABLE book_mappings (
    abs_library_item_id TEXT UNIQUE,  -- Can't support multiple users!
    bookwyrm_book_id TEXT
);
```

**Corrected Schema (Multi-User)**:
```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    abs_username TEXT,
    bookwyrm_username TEXT,
    -- ... encrypted credentials
);

CREATE TABLE book_mappings (
    user_id INTEGER,
    abs_library_item_id TEXT,
    bookwyrm_book_id TEXT,
    UNIQUE(user_id, abs_library_item_id)  -- Per-user mappings
);
```

**Why This Matters**:
- Supports household with multiple readers
- Avoids painful migration later
- Enterprise-ready from day one

---

### Issue 3: Pause Detection Strategy ❌→✅

**Original Plan**:
- Wait 5 minutes of inactivity before syncing

**Corrected Strategy**:
```python
sync_triggers = {
    'progress_delta': 5,            # Sync every 5% change
    'inactivity_minutes': 2,        # 2 min inactivity (not 5)
    'explicit_pause': True,         # If ABS sends pause event
    'completion': True,             # Always sync on finish
    'min_interval_seconds': 60      # Never spam (max 1/min)
}
```

**Why This Matters**:
- 5 minutes is too long for audiobooks (users pause frequently)
- Multiple triggers = better accuracy
- Prevents spam to BookWyrm

---

### Issue 4: Book Matching Confidence ❌→✅

**Original Plan**:
- 70% confidence = auto-add book

**Corrected Thresholds**:
```python
confidence_actions = {
    1.00: 'auto_add',           # ISBN exact match
    0.95: 'auto_add',           # ASIN match
    0.90: 'auto_add_with_log',  # High fuzzy match
    0.80: 'suggest_manual',     # Medium - needs review
    0.00: 'skip_with_warning'   # Low - don't add
}
```

**Why This Matters**:
- 70% causes false positives
- "The Hobbit" might match wrong edition
- Higher threshold = fewer errors

---

### Issue 5: Alerts Changed to ntfy + Webhooks ✅

**Updated From**:
- Generic "webhook alerts"

**Updated To**:
- **ntfy notifications** - Push notifications to phone/desktop
- **Webhook support** - For custom integrations
- **Prometheus metrics** - For monitoring

**Example Configuration**:
```env
# ntfy notifications
NTFY_URL=https://ntfy.sh/audiobook-sync
NTFY_PRIORITY=default

# Webhooks
ENABLE_WEBHOOKS=true
WEBHOOK_URL=https://your-server.com/webhook
```

---

## 📚 New Features Added

### 1. Manual Mapping Interface
```
POST /api/mappings              # Create manual mapping
GET /api/unmatched-books        # List books needing mapping
GET /api/search-suggestions     # Get BookWyrm search results
```

### 2. Import/Export Utilities
```bash
# Backfill existing audiobook progress
python -m src.cli import-all-books --backfill-progress

# Export book mappings
python -m src.cli export-mappings --format json

# Backup database
python -m src.cli backup --schedule daily
```

### 3. Monitoring & Metrics
```
GET /metrics                    # Prometheus metrics
GET /api/dashboard/stats        # Dashboard data
GET /api/sync-history           # Sync history
```

### 4. Dry-Run Mode
```env
DRY_RUN=true  # Test without making actual changes to BookWyrm
```

### 5. Rate Limiting Protection
```python
# Automatic rate limiting
max_requests_per_minute = 30
handle_429_with_backoff = True
respect_retry_after_header = True
```

---

## 🎯 Implementation Approach

### Designed for Parallel AI Agents

**IMPLEMENTATION.md provides**:
- Detailed prompts for each agent
- File assignments to avoid conflicts
- Testing requirements
- Code quality standards
- MASTER_TODO.md update instructions

**Example Phase 1 Division**:
- **Agent 1**: Project setup, config, Docker
- **Agent 2**: Database models, encryption
- **Agent 3**: FastAPI skeleton, logging
- **Integration Agent**: Combine and test

**Key Instructions**:
✅ Keep code simple and secure  
✅ Test thoroughly at each step  
✅ Update MASTER_TODO.md (never delete items)  
✅ Use subagents for parallel work  
✅ Follow type hints and docstring standards  

---

## 📊 Comparison: Old vs New Plan

| Aspect | Original Plan | Corrected Plan |
|--------|--------------|----------------|
| **BookWyrm Auth** | ❌ HTTP Signatures | ✅ Session + CSRF |
| **Multi-User** | ❌ Single user only | ✅ Multi-user from start |
| **Pause Detection** | ❌ 5 min timeout only | ✅ Multiple triggers |
| **Match Confidence** | ❌ 70% threshold | ✅ 90%+ for auto-add |
| **Manual Mapping** | ❌ Not included | ✅ Full API + UI |
| **Monitoring** | ❌ Basic logging | ✅ ntfy + webhooks + Prometheus |
| **Import Tools** | ❌ Not included | ✅ CLI utilities |
| **Dry-Run Mode** | ❌ Not included | ✅ Test mode available |
| **Rate Limiting** | ❌ Not addressed | ✅ Built-in protection |
| **Implementation** | ❌ Linear phases | ✅ Parallel agents |

---

## ✅ Verification Checklist

- [x] Original plan archived to `old/`
- [x] README.md created with project overview
- [x] MASTER_TODO.md created with all phases
- [x] RESEARCH.md created with corrected findings
- [x] ARCHITECTURE.md created with multi-user schema
- [x] IMPLEMENTATION.md created with AI agent prompts
- [x] All critical flaws corrected
- [x] New features documented
- [x] ntfy + webhook support added
- [x] Security considerations included
- [x] Testing strategies defined
- [x] No "corrected" or "updated" in filenames (clean names)

---

## 🚀 Next Steps

### For AI Agents Starting Implementation:

1. **Read Documents in Order**:
   - README.md → Overview
   - RESEARCH.md → Understand the problem
   - ARCHITECTURE.md → Understand the solution
   - IMPLEMENTATION.md → Get your tasks
   - MASTER_TODO.md → Track progress

2. **Start with Phase 1**:
   - Follow IMPLEMENTATION.md prompts
   - Three parallel agents for Phase 1
   - Integration agent combines work
   - Update MASTER_TODO.md

3. **Continue Through Phases**:
   - Complete phases sequentially
   - Use parallel agents within each phase
   - Test thoroughly at each step
   - Never skip testing

4. **Final Validation**:
   - E2E test with real ABS + BookWyrm
   - Performance test (50 concurrent users)
   - Security audit
   - Documentation review

---

## 📖 Document Cross-References

**README.md**:
- Quick start guide
- Points to all other docs
- Feature overview

**MASTER_TODO.md**:
- Canonical task list
- Never delete completed items
- Update after each task

**RESEARCH.md**:
- Why BookWyrm over StoryGraph
- ABS WebSocket events
- BookWyrm session auth approach

**ARCHITECTURE.md**:
- Database schema (multi-user)
- Data flow diagrams
- Component specifications
- API endpoints

**IMPLEMENTATION.md**:
- Phase-by-phase prompts
- Agent division strategy
- Testing requirements
- Code quality standards

**AGENTS.md**:
- Python coding guidelines
- Security requirements
- Git workflow

---

## 🎓 Key Learnings

### 1. Always Verify API Authentication Methods
- Original plan assumed ActivityPub for everything
- BookWyrm uses different auth for users vs servers
- Testing with real API would have caught this early

### 2. Design for Scale from Day One
- Multi-user support added later is painful
- Database migrations are risky
- Extra upfront design saves time later

### 3. Multiple Sync Triggers Are Better
- Single timeout is insufficient
- Progress delta + inactivity + explicit pause = robust
- Prevents both spam and missed updates

### 4. High Confidence Prevents Bad Matches
- Book matching is hard
- False positives frustrate users
- Better to require manual mapping than auto-add wrong book

### 5. Monitoring Is Not Optional
- Alerts (ntfy) for immediate issues
- Metrics (Prometheus) for trends
- Webhooks for integrations
- All three serve different purposes

---

## 🔒 Security Highlights

### Encryption
```python
# All sensitive data encrypted
from cryptography.fernet import Fernet

encrypted_password = fernet.encrypt(password.encode())
encrypted_session = fernet.encrypt(session_cookie.encode())
```

### CSRF Protection
```python
# All POST requests include CSRF token
data = {
    'book': book_id,
    'progress': 50,
    'csrfmiddlewaretoken': csrf_token  # Critical!
}
```

### Rate Limiting
```python
# Prevent abuse and respect BookWyrm
rate_limiter = TokenBucket(
    capacity=30,       # 30 requests
    refill_rate=0.5    # per minute
)
```

### Input Validation
```python
# Pydantic validates all inputs
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8)
```

---

## 📈 Success Metrics

**After implementation, measure**:
- Sync success rate (target: >99%)
- Average sync latency (target: <2 seconds)
- Book matching accuracy (target: >95% auto-matched)
- Session uptime (target: >99.9%)
- Zero credential leaks
- Zero CSRF failures

---

## 🎉 Summary

**Original Plan**: Good research, wrong implementation approach  
**Corrected Plan**: Same great research, correct implementation  

**Major Changes**:
1. ✅ BookWyrm auth completely rewritten (session-based)
2. ✅ Multi-user support from day one
3. ✅ Smarter pause detection (multiple triggers)
4. ✅ Higher matching confidence (90%+ for auto-add)
5. ✅ Comprehensive monitoring (ntfy + webhooks + Prometheus)
6. ✅ Admin features (manual mapping, import, dry-run)
7. ✅ AI agent implementation guide

**Ready to build**: Yes! Start with Phase 1 in IMPLEMENTATION.md

---

**All master documents created. Implementation can begin!** 🚀

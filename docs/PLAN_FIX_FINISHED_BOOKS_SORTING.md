# Implementation Plan: Fix Finished Books Sorting

**Date**: February 17, 2026  
**Issue**: System syncs old finished books instead of most recently finished books  
**Status**: Ready for Implementation

---

## Executive Summary

The sync service is currently using `lastUpdate` timestamp to sort finished books, which gets updated whenever the book is touched (library re-scan, metadata edit, etc.), not when the book was actually finished. This causes OLD books to be synced instead of RECENTLY FINISHED books.

**Root Cause**: Wrong sort field  
**Solution**: Use `finishedAt` timestamp instead of `lastUpdate`  
**Impact**: One-line fix in `progress_poller.py`  
**Risk**: Low - simple field change with fallback for missing timestamps

---

## Problem Statement

### Current Behavior
- User finishes "Defiance of the Fall 16", "Convergence", "Path of Ascension 7" (recently)
- System syncs "Dungeon Crawler" books and other OLD finished books
- These old books have recent `lastUpdate` timestamps due to library maintenance

### Expected Behavior
- System should sync the 5 most RECENTLY FINISHED books
- Based on when user clicked "Mark Finished", not library scan dates

### Evidence
```
Total: 74 finished books
Missing finishedAt: 6 books (8% - edge cases from old ABS versions)

CURRENT SORT (by lastUpdate):
1. Some old book | 2026-02-11 (library re-scan)
2. Another old book | 2026-02-11 (library re-scan)
3. Dungeon Crawler | 2026-02-11 (metadata update)
4. Old book | 2026-02-06
5. Very old book | 2025-12-10

PROPOSED SORT (by finishedAt):
1. Recent book | 2026-02-11 (actually finished recently)
2. Recent book 2 | 2026-02-11 (actually finished recently)
3. Recent book 3 | 2026-02-11 (actually finished recently)
4. Newer book | 2026-02-09
5. Another new book | 2025-12-10
```

---

## Technical Analysis

### Available Timestamp Fields (from ABS API `/api/me`)

| Field | Type | Purpose | Use Case |
|-------|------|---------|----------|
| `lastUpdate` | int (ms) | Last time progress was modified | **CURRENT** (wrong) |
| `finishedAt` | int (ms) | When user clicked "Mark Finished" | **PROPOSED** (correct) |
| `startedAt` | int (ms) | When book was first started | Not relevant |

**Key Finding**: `finishedAt` is exactly what we need, but 6/74 books (8%) are missing this field (likely from older ABS versions or edge cases).

### Current Implementation

**File**: `src/audiobookshelf/progress_poller.py`  
**Method**: `_filter_relevant_books()`  
**Line**: 197

```python
# Current (WRONG)
finished.sort(key=lambda x: x.get("lastUpdate", 0), reverse=True)
```

**Why it's wrong:**
- `lastUpdate` changes when:
  - Library is re-scanned
  - Metadata is edited
  - Files are moved/modified
  - ANY progress interaction happens
- Does NOT correlate with "when finished"

### Proposed Fix

```python
# Proposed (CORRECT)
finished.sort(key=lambda x: x.get("finishedAt") or x.get("lastUpdate") or 0, reverse=True)
```

**Why it's correct:**
- `finishedAt` is set when user clicks "Mark Finished"
- Never changes after being set (immutable)
- Fallback to `lastUpdate` for books missing `finishedAt` (8% edge case)
- Fallback to `0` for completely missing timestamps (shouldn't happen)

---

## Implementation Steps

### Phase 1: Code Fix (5 minutes)

**File to modify**: `src/audiobookshelf/progress_poller.py`

**Line 197** - Change sort key:
```python
# OLD
finished.sort(key=lambda x: x.get("lastUpdate", 0), reverse=True)

# NEW
finished.sort(key=lambda x: x.get("finishedAt") or x.get("lastUpdate") or 0, reverse=True)
```

**Line 171** - Update docstring:
```python
# OLD
- Include only the LAST 5 finished books (by lastUpdate timestamp)

# NEW
- Include only the LAST 5 finished books (by finishedAt timestamp, fallback to lastUpdate)
```

**Line 196** - Update comment:
```python
# OLD
# Sort finished books by lastUpdate (most recent first)

# NEW
# Sort finished books by finishedAt (most recent first), fallback to lastUpdate
```

### Phase 2: Testing (10 minutes)

**Test 1: Verify Sorting Logic**
```bash
# Restart container
docker-compose restart audiobook-sync

# Monitor logs for book filtering
docker logs audiobook-sync -f | grep -i "book filter"

# Should see: "Book filter: 11 in-progress, 5 recent finished (out of 74 total finished)"
```

**Test 2: Verify Correct Books Are Synced**
```bash
# Check which books are being synced
docker logs audiobook-sync -f | grep -i "Defiance\|Convergence\|Path of Ascension"

# Should see matching attempts for:
# - Defiance of the Fall 16
# - Convergence
# - Path of Ascension 7
# - (2 more recently finished books)
```

**Test 3: Verify No Dungeon Crawler Books**
```bash
docker logs audiobook-sync -f | grep -i "dungeon"

# Should NOT see Dungeon Crawler books being synced (unless legitimately recent)
```

### Phase 3: Documentation (5 minutes)

**Update TROUBLESHOOT.md** with:
```markdown
## Issue 4: Wrong Finished Books Being Synced

**Symptom**:
- Old finished books (Dungeon Crawler, etc.) being synced instead of recently finished books
- Books that were finished months/years ago appearing in sync

**Root Cause**:
- System was sorting by `lastUpdate` timestamp instead of `finishedAt`
- `lastUpdate` changes when library is re-scanned or metadata is edited
- `finishedAt` is set once when user clicks "Mark Finished" and never changes

**Solution**:
- Changed sort key in `src/audiobookshelf/progress_poller.py` line 197
- Now uses `finishedAt` with fallback to `lastUpdate` for edge cases
- Fixed in commit [COMMIT_HASH]

**Status**: ✅ RESOLVED
```

---

## Edge Cases & Considerations

### Edge Case 1: Books Missing `finishedAt` (6/74 books - 8%)
**Handling**: Fallback to `lastUpdate`  
**Impact**: These books will still appear in sort, but lower priority than books with `finishedAt`  
**Risk**: Low - only affects 8% of books

### Edge Case 2: Books Finished at Same Timestamp
**Handling**: Python's `sort()` is stable - preserves original order for ties  
**Impact**: None - order will be consistent  
**Risk**: None

### Edge Case 3: User Re-Finishes a Book
**Scenario**: User re-listens and marks finished again  
**Behavior**: `finishedAt` gets updated to new timestamp  
**Impact**: Book will appear as "recently finished" again (correct behavior)  
**Risk**: None

### Edge Case 4: Migration from Old ABS Version
**Scenario**: User upgrades ABS, old books don't have `finishedAt`  
**Behavior**: Falls back to `lastUpdate`  
**Impact**: Old books without `finishedAt` will be de-prioritized  
**Risk**: Low - user can manually trigger sync if needed

---

## Rollback Plan

If the fix causes issues:

```bash
# Revert the change
git revert [COMMIT_HASH]

# Rebuild and restart
docker-compose build audiobook-sync
docker-compose restart audiobook-sync
```

**Rollback Risk**: Very low - single line change with minimal dependencies

---

## Testing Checklist

- [ ] Code change applied to `progress_poller.py`
- [ ] Docstring updated to reflect `finishedAt`
- [ ] Comment updated to reflect new logic
- [ ] Docker container rebuilt
- [ ] Container restarted successfully
- [ ] Log monitoring shows correct book count (5 recent finished)
- [ ] Recently finished books appear in sync logs
- [ ] Old books (Dungeon Crawler) do NOT appear unless legitimately recent
- [ ] TROUBLESHOOT.md updated with fix documentation

---

## Success Criteria

✅ **Primary**: The 5 most recently finished books are synced  
✅ **Secondary**: Old books like "Dungeon Crawler" are NOT synced unless recently finished  
✅ **Tertiary**: Books missing `finishedAt` (8%) still handled gracefully  

---

## Time Estimate

- **Code Changes**: 5 minutes
- **Testing**: 10 minutes
- **Documentation**: 5 minutes
- **Total**: 20 minutes

---

## Dependencies

None - this is a standalone fix with no external dependencies.

---

## Follow-Up Tasks

### Optional Enhancements (NOT required for this fix)

1. **Make count configurable**
   - Add `SYNC_FINISHED_BOOKS_COUNT=5` environment variable
   - Allow users to sync more/fewer books
   - Priority: Low (current hardcoded 5 is reasonable)

2. **Add debug logging**
   - Log which books are selected with timestamps
   - Help troubleshoot future sorting issues
   - Priority: Medium

3. **Add API endpoint to trigger manual sync**
   - Allow user to force sync specific books
   - Useful for edge cases
   - Priority: Low

---

## References

- **ABS API Docs**: https://api.audiobookshelf.org/
- **Research Doc**: `RESEARCH.md` (line 96-105 - Progress Event Data)
- **Current Code**: `src/audiobookshelf/progress_poller.py` (line 163-207)
- **Related Issue**: Sync errors with old finished books
- **User Report**: "Dungeon Crawler" books syncing instead of recent books

---

**Status**: ✅ Ready for implementation  
**Next Step**: Apply code fix and test

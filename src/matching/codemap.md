# Matching Module

## Responsibility

Provides multi-strategy book matching to connect Audiobookshelf books with BookWyrm books. Implements priority-based matching with confidence scoring to determine whether matches should be auto-added, suggested for manual review, or skipped.

## Design

**Strategy Pattern**: Each matching strategy is a separate class:
- `IsbnMatcher` - Exact ISBN-13/ISBN-10 matching (confidence: 0.99)
- `AsinMatcher` - Exact ASIN matching (confidence: 0.98)
- `OpenLibraryMatcher` - Exact OpenLibrary ID matching (confidence: 0.97)
- `FuzzyMatcher` - String similarity matching (variable confidence)

**Confidence Scoring System**:
- `ConfidenceScore` dataclass with score (0.0-1.0), level, strategy, details, and action
- Levels: VERY_HIGH (95%+), HIGH (90-94%), MEDIUM (80-89%), LOW (<80%)
- Actions: "auto_add", "suggest", "skip"

**Text Normalization**: `normalizers.py` provides:
- Title normalization (lowercase, remove articles/subtitles/punctuation)
- Author normalization (handles "Last, First" format, expands initials)
- ISBN normalization (converts ISBN-10 to ISBN-13)

**Priority Ordering**: Strategies tried in order until threshold met:
1. ISBN exact match
2. ASIN exact match
3. OpenLibrary ID exact match
4. Fuzzy title+author match
5. Title-only fuzzy match (if enabled)

## Flow

```
Audiobookshelf Book (dict)
         │
         ▼
   BookMatcher.match_book()
         │
         ├─► Try ISBN match ──► BookWyrm API (get_book_by_isbn)
         │
         ├─► Try ASIN match ──► BookWyrm API (get_book_by_openlibrary_id)
         │
         ├─► Try OpenLibrary match ──► BookWyrm API
         │
         ├─► Try Fuzzy (title+author) ──► Search + fuzzy_match_combined()
         │
         └─► Try Title-only (optional) ──► Search + similarity scoring
                   │
                   ▼
            MatchResult
         (success/book_id/confidence/strategy/candidates)
                   │
                   ▼
         Decision: auto_add / suggest / skip
```

**Key Flow Points**:
1. `BookMatcher.match_book()` orchestrates all strategies in priority order
2. Each strategy returns `MatchResult` with confidence score
3. If confidence >= threshold, returns immediately (first match wins)
4. If no match meets threshold, returns failure with all candidates
5. `MatchResult` provides `is_auto_addable()` and `is_manual_review_needed()` helpers

## Integration

**Inbound**:
- Receives Audiobookshelf book dicts from sync service
- Input dict keys: `title`, `author`, `isbn`, `asin`, `openlibrary_id`

**Outbound**:
- Uses `BookWyrmClient` to query BookWyrm API:
  - `search_book(title, author)` - fuzzy search
  - `get_book_by_isbn(isbn)` - exact ISBN lookup
  - `get_book_by_openlibrary_id(id)` - exact OpenLibrary ID lookup
- Returns `MatchResult` to caller (sync service) with book_id and confidence

**Key Dependencies**:
- `src.bookwyrm.client` - BookWyrmClient
- `src.bookwyrm.models` - BookWyrmBook
- `src.constants` - Confidence thresholds

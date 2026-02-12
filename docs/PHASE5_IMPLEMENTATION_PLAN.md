# Phase 5 Implementation Plan: Book Matching Logic

**Phase**: 5 - Book Matching Logic  
**Duration**: Week 4 (~3-4 days)  
**Prerequisites**: Phases 1-4 complete  
**Goal**: Implement intelligent book matching between Audiobookshelf and BookWyrm

---

## 📋 Objectives

1. Implement multi-strategy book matching (ISBN, ASIN, Title+Author)
2. Create fuzzy string matching with confidence scoring
3. Implement confidence-based actions (auto-add, suggest, skip)
4. Add comprehensive logging for debugging mismatches
5. Write extensive tests for all matching scenarios

---

## 🏗️ Architecture Overview

```
src/matching/
├── __init__.py           # Package exports
├── book_matcher.py       # Main matching orchestrator
├── fuzzy_match.py        # Fuzzy string matching utilities
├── confidence.py         # Confidence scoring logic
└── normalizers.py        # Text normalization utilities

tests/unit/
├── test_book_matcher.py  # Main matching tests
├── test_fuzzy_match.py   # Fuzzy matching tests
├── test_confidence.py    # Confidence scoring tests
└── test_normalizers.py   # Normalization tests
```

---

## 📁 Files to Create

### 1. `src/matching/__init__.py`

```python
"""
Book matching module for Audiobookshelf to BookWyrm sync.

Provides intelligent book matching with multiple strategies and confidence scoring.
"""

from src.matching.book_matcher import BookMatcher, MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceScore, ConfidenceLevel
from src.matching.fuzzy_match import fuzzy_match_title, fuzzy_match_author
from src.matching.normalizers import normalize_title, normalize_author, normalize_isbn

__all__ = [
    "BookMatcher",
    "MatchResult",
    "MatchStrategy",
    "ConfidenceScore",
    "ConfidenceLevel",
    "fuzzy_match_title",
    "fuzzy_match_author",
    "normalize_title",
    "normalize_author",
    "normalize_isbn",
]
```

**Lines**: ~25  
**Tests**: N/A (package init)

---

### 2. `src/matching/normalizers.py`

**Purpose**: Text normalization for consistent matching

**Functions**:
- `normalize_title(title: str) -> str` - Normalize book title
- `normalize_author(author: str) -> str` - Normalize author name
- `normalize_isbn(isbn: str) -> str` - Normalize ISBN (strip hyphens, validate)
- `remove_articles(text: str) -> str` - Remove "The", "A", "An"
- `remove_subtitles(title: str) -> str` - Remove subtitles after ":"

**Features**:
- Convert to lowercase
- Remove punctuation
- Remove leading articles ("The", "A", "An")
- Strip whitespace
- Handle multiple author formats (Last, First → First Last)
- ISBN validation and normalization

**Lines**: ~150  
**Tests**: 20+ tests

**Example**:
```python
normalize_title("The Great Gatsby: A Novel")  # → "great gatsby"
normalize_author("Fitzgerald, F. Scott")      # → "f scott fitzgerald"
normalize_isbn("978-0-12345-678-9")           # → "9780123456789"
```

---

### 3. `src/matching/fuzzy_match.py`

**Purpose**: Fuzzy string matching utilities

**Functions**:
- `fuzzy_match_title(title1: str, title2: str) -> float` - Match titles (0.0-1.0)
- `fuzzy_match_author(author1: str, author2: str) -> float` - Match authors (0.0-1.0)
- `fuzzy_match_combined(title1: str, author1: str, title2: str, author2: str) -> float` - Combined match score
- `levenshtein_ratio(s1: str, s2: str) -> float` - Levenshtein distance ratio

**Strategy**:
1. Normalize both strings
2. Use `SequenceMatcher` for similarity ratio
3. Apply bonus for exact matches
4. Apply penalty for length difference
5. Handle edge cases (empty strings, None values)

**Lines**: ~200  
**Tests**: 25+ tests

**Example**:
```python
fuzzy_match_title("The Great Gatsby", "Great Gatsby")  # → 0.95
fuzzy_match_author("F. Scott Fitzgerald", "Fitzgerald, F Scott")  # → 0.92
fuzzy_match_combined("Dune", "Frank Herbert", "Dune", "Herbert, Frank")  # → 0.98
```

---

### 4. `src/matching/confidence.py`

**Purpose**: Confidence scoring and action determination

**Classes**:

```python
class ConfidenceLevel(Enum):
    """Confidence levels for matching."""
    VERY_HIGH = "very_high"  # 95%+ - Auto-add
    HIGH = "high"            # 90-94% - Auto-add with logging
    MEDIUM = "medium"        # 80-89% - Suggest for manual review
    LOW = "low"              # <80% - Skip with warning

class ConfidenceScore:
    """Confidence score with reasoning."""
    score: float              # 0.0-1.0
    level: ConfidenceLevel    # Confidence level
    strategy: str             # Matching strategy used
    details: dict[str, Any]   # Match details
    action: str               # Recommended action

    def should_auto_add(self) -> bool
    def should_suggest(self) -> bool
    def should_skip(self) -> bool
```

**Functions**:
- `calculate_confidence(match_scores: dict[str, float], strategy: str) -> ConfidenceScore`
- `get_action_for_confidence(score: float) -> str`

**Lines**: ~150  
**Tests**: 15+ tests

**Example**:
```python
score = ConfidenceScore(
    score=0.96,
    level=ConfidenceLevel.VERY_HIGH,
    strategy="isbn_exact",
    details={"isbn_match": True},
    action="auto_add"
)
assert score.should_auto_add() == True
```

---

### 5. `src/matching/book_matcher.py`

**Purpose**: Main book matching orchestrator

**Classes**:

```python
class MatchStrategy(Enum):
    """Book matching strategies."""
    ISBN_EXACT = "isbn_exact"          # ISBN-13 exact match
    ASIN_EXACT = "asin_exact"          # ASIN exact match
    TITLE_AUTHOR_FUZZY = "title_author_fuzzy"  # Fuzzy title+author match
    TITLE_ONLY_FUZZY = "title_only_fuzzy"      # Fuzzy title-only match

class MatchResult:
    """Result of book matching attempt."""
    success: bool
    book_id: Optional[int]             # BookWyrm book ID
    confidence: ConfidenceScore
    strategy: MatchStrategy
    candidates: list[dict[str, Any]]   # All candidates considered
    timestamp: datetime

    def is_auto_addable(self) -> bool
    def is_manual_review_needed(self) -> bool

class BookMatcher:
    """Matches Audiobookshelf books to BookWyrm books."""
    
    def __init__(self, bookwyrm_client: BookWyrmClient)
    
    async def match_book(
        self,
        abs_book: dict[str, Any],
        min_confidence: float = 0.80
    ) -> MatchResult
    
    async def _try_isbn_match(self, isbn: str) -> Optional[dict]
    async def _try_asin_match(self, asin: str) -> Optional[dict]
    async def _try_fuzzy_match(self, title: str, author: str) -> Optional[dict]
    
    def _calculate_match_confidence(
        self,
        abs_book: dict,
        bw_book: dict,
        strategy: MatchStrategy
    ) -> ConfidenceScore
    
    def _rank_candidates(
        self,
        abs_book: dict,
        candidates: list[dict]
    ) -> list[tuple[dict, ConfidenceScore]]
```

**Matching Priority**:
1. **ISBN exact match** (confidence: 0.99) - Best match
2. **ASIN exact match** (confidence: 0.98) - Very reliable
3. **Fuzzy title+author match** (confidence: variable 0.0-0.95)
4. **Fuzzy title-only match** (confidence: variable 0.0-0.85)

**Lines**: ~400  
**Tests**: 30+ tests

**Example**:
```python
matcher = BookMatcher(bookwyrm_client)

abs_book = {
    "title": "Project Hail Mary",
    "author": "Andy Weir",
    "isbn": "9780593135204",
    "asin": "B08FHBV4ZX"
}

result = await matcher.match_book(abs_book)

if result.is_auto_addable():
    # Add to BookWyrm automatically
    await bookwyrm_client.add_to_shelf(result.book_id)
elif result.is_manual_review_needed():
    # Flag for manual review
    logger.warning(f"Book needs manual review: {result.confidence}")
else:
    # Skip
    logger.info(f"Skipping book with low confidence: {result.confidence}")
```

---

## 🧪 Testing Strategy

### Unit Tests

#### `tests/unit/test_normalizers.py` (20+ tests)
- Title normalization (articles, punctuation, case)
- Author normalization (name formats, punctuation)
- ISBN normalization (hyphens, validation)
- Edge cases (None, empty strings, Unicode)

#### `tests/unit/test_fuzzy_match.py` (25+ tests)
- Exact matches (score = 1.0)
- Similar titles (score 0.8-0.95)
- Different titles (score < 0.5)
- Author name variations
- Combined matching
- Edge cases

#### `tests/unit/test_confidence.py` (15+ tests)
- Confidence level calculation
- Action determination
- Score thresholds
- Strategy weighting

#### `tests/unit/test_book_matcher.py` (30+ tests)
- ISBN exact match
- ASIN exact match
- Fuzzy title+author match
- Fuzzy title-only match
- Multi-candidate ranking
- Confidence threshold filtering
- Error handling (BookWyrm API errors)
- Edge cases (no matches, multiple matches)

### Integration Tests (Phase 9)
- End-to-end matching with real BookWyrm API
- Large dataset matching (100+ books)
- Performance testing
- False positive rate measurement

---

## 📊 Success Metrics

1. **Accuracy**: >95% correct matches on test dataset
2. **Coverage**: >90% code coverage
3. **False Positive Rate**: <2% (incorrect auto-adds)
4. **Manual Review Rate**: <10% of all books
5. **Performance**: <500ms average per match (including API calls)

---

## 🔧 Configuration

Add to `src/config.py`:

```python
class Settings(BaseSettings):
    # ... existing settings ...
    
    # Book Matching Settings
    AUTO_ADD_CONFIDENCE_THRESHOLD: float = 0.90
    SUGGEST_CONFIDENCE_THRESHOLD: float = 0.80
    FUZZY_MATCH_THRESHOLD: float = 0.85
    ISBN_MATCH_CONFIDENCE: float = 0.99
    ASIN_MATCH_CONFIDENCE: float = 0.98
    MAX_SEARCH_RESULTS: int = 10
    ENABLE_FUZZY_MATCHING: bool = True
    ENABLE_TITLE_ONLY_MATCHING: bool = False
```

---

## 📝 Implementation Steps

### Step 1: Create Normalizers (~2 hours)
1. Create `src/matching/normalizers.py`
2. Implement title/author/ISBN normalization
3. Write 20+ unit tests
4. Run tests and verify 100% passing

### Step 2: Create Fuzzy Matching (~3 hours)
1. Create `src/matching/fuzzy_match.py`
2. Implement fuzzy matching with SequenceMatcher
3. Write 25+ unit tests
4. Benchmark performance

### Step 3: Create Confidence Scoring (~2 hours)
1. Create `src/matching/confidence.py`
2. Implement confidence calculation and action logic
3. Write 15+ unit tests
4. Test threshold boundaries

### Step 4: Create Book Matcher (~4 hours)
1. Create `src/matching/book_matcher.py`
2. Implement multi-strategy matching
3. Implement candidate ranking
4. Write 30+ unit tests
5. Test with real BookWyrm API (manual)

### Step 5: Integration & Documentation (~2 hours)
1. Create `src/matching/__init__.py`
2. Add configuration to `src/config.py`
3. Create usage examples
4. Update MASTER_TODO.md
5. Create Phase 5 completion summary

**Total Estimated Time**: ~13 hours (~2 days)

---

## 🚀 Parallel Execution Plan (Optional)

If using AI subagents for parallel development:

### Agent 1: Normalizers + Tests
- Create `src/matching/normalizers.py`
- Create `tests/unit/test_normalizers.py`
- Run tests and ensure 100% passing

### Agent 2: Fuzzy Matching + Tests
- Create `src/matching/fuzzy_match.py`
- Create `tests/unit/test_fuzzy_match.py`
- Depends on: Agent 1 (normalizers)

### Agent 3: Confidence Scoring + Tests
- Create `src/matching/confidence.py`
- Create `tests/unit/test_confidence.py`
- Independent of other agents

### Agent 4: Book Matcher + Tests
- Create `src/matching/book_matcher.py`
- Create `tests/unit/test_book_matcher.py`
- Depends on: Agents 1, 2, 3

### Integration Agent
- Create `src/matching/__init__.py`
- Update `src/config.py`
- Create examples and documentation
- Run all tests together
- Depends on: All agents

**Parallel Execution Time**: ~6-8 hours (with proper coordination)

---

## ⚠️ Potential Challenges

1. **Author Name Variations**: "Tolkien, J.R.R." vs "J. R. R. Tolkien" vs "John Ronald Reuel Tolkien"
   - **Solution**: Normalize to "firstname lastname" format, compare initials

2. **Subtitle Handling**: "Dune" vs "Dune: The Complete Novel"
   - **Solution**: Remove subtitles for matching, include in logging

3. **Edition Differences**: Different ISBNs for same book (hardcover, paperback, special edition)
   - **Solution**: Fall back to title+author fuzzy match if ISBN doesn't match

4. **Performance**: Multiple API calls per book
   - **Solution**: Cache results, batch requests where possible

5. **False Positives**: Common titles ("The One", "The Book")
   - **Solution**: Require author match for common titles, use higher threshold

---

## 📚 Dependencies

**New Dependencies**: None (uses Python stdlib)

**Existing Dependencies**:
- `difflib.SequenceMatcher` - Fuzzy matching
- `re` - Regex for normalization
- `src.bookwyrm.client.BookWyrmClient` - API calls

---

## ✅ Definition of Done

- [ ] All 4 core files created and implemented
- [ ] All 4 test files created with 90+ tests
- [ ] All tests passing (100%)
- [ ] Code coverage >90% for matching module
- [ ] Black formatting applied
- [ ] flake8 linting passes
- [ ] Type hints on all functions
- [ ] Docstrings written (Google style)
- [ ] Configuration added to `src/config.py`
- [ ] Usage examples created
- [ ] Phase 5 completion summary written
- [ ] MASTER_TODO.md updated

---

## 🎯 Next Phase

**Phase 6: Progress Sync Logic** (Week 4-5)
- Implement PauseDetector class
- Implement ProgressSyncer class
- Integrate BookMatcher for auto-add
- Add conflict resolution
- Write comprehensive tests

---

## 📖 References

- Python `difflib` documentation: https://docs.python.org/3/library/difflib.html
- ISBN specification: https://www.isbn-international.org/
- BookWyrm search API: `/search.json?q={query}&type=book`

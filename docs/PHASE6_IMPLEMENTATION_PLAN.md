# Phase 6 Implementation Plan: Progress Sync Logic

**Phase**: 6 - Progress Sync Logic  
**Duration**: Week 4-5 (~4-5 days)  
**Prerequisites**: Phases 1-5 complete  
**Goal**: Implement real-time progress synchronization between Audiobookshelf and BookWyrm

---

## 📋 Objectives

1. Implement PauseDetector for intelligent pause detection
2. Create ProgressSyncer to orchestrate sync operations
3. Integrate BookMatcher for automatic book matching
4. Handle progress conversion (time → percentage)
5. Implement idempotency and conflict resolution
6. Add comprehensive error handling and retry logic
7. Write extensive tests for all sync scenarios

---

## 🏗️ Architecture Overview

```
src/sync/
├── __init__.py              # Package exports
├── pause_detector.py        # Pause detection logic (Agent 1)
├── progress_syncer.py       # Main sync orchestrator (Agent 2)
└── progress_converter.py    # Time to percentage conversion (Agent 1)

tests/unit/
├── test_pause_detector.py   # Pause detection tests (Agent 1)
├── test_progress_syncer.py  # Sync orchestrator tests (Agent 2)
└── test_progress_converter.py # Conversion tests (Agent 1)
```

---

## 🤖 Parallel Implementation Strategy

### Agent Assignment

**Agent 1**: PauseDetector + ProgressConverter
- Files: `pause_detector.py`, `progress_converter.py`
- Tests: `test_pause_detector.py`, `test_progress_converter.py`
- No file conflicts with Agent 2

**Agent 2**: ProgressSyncer
- Files: `progress_syncer.py`
- Tests: `test_progress_syncer.py`
- No file conflicts with Agent 1

**Coordination**: Both agents work independently, Agent 2 imports Agent 1's modules

---

## 📁 Task 1: PauseDetector & ProgressConverter (Agent 1)

### Prompt for Agent 1

```
You are implementing the PauseDetector and ProgressConverter modules for an Audiobookshelf to BookWyrm sync service.

CONTEXT:
- Project root: /home/twebb/code/audiobook-storygraph
- Python 3.11+, async/await pattern
- Follow existing code patterns in src/matching/ and src/bookwyrm/
- Use Pydantic for data models
- Write comprehensive tests with pytest-asyncio

YOUR TASKS:

1. CREATE src/sync/pause_detector.py:
   - Implement PauseDetector class
   - Track listening activity per user per book
   - Detect pauses using multiple strategies:
     * Explicit pause events (if available from ABS)
     * Inactivity threshold (2 minutes configurable)
     * Progress delta threshold (5% change configurable)
     * Minimum sync interval (60 seconds configurable)
   - Use dataclasses for state tracking
   - Add logging for all pause detection events
   - Type hints on all functions

2. CREATE src/sync/progress_converter.py:
   - Implement ProgressConverter class
   - Convert time (seconds) to percentage (0.0-1.0)
   - Handle edge cases (division by zero, invalid values)
   - Calculate percentage from currentTime/duration
   - Add validation for inputs
   - Type hints on all functions

3. CREATE tests/unit/test_pause_detector.py:
   - Test inactivity detection (30+ tests)
   - Test progress delta detection
   - Test minimum interval enforcement
   - Test explicit pause events
   - Test edge cases (no activity, rapid updates, etc.)
   - Mock datetime for time-based tests
   - Aim for 95%+ coverage

4. CREATE tests/unit/test_progress_converter.py:
   - Test basic conversion (20+ tests)
   - Test edge cases (zero duration, negative values, etc.)
   - Test percentage clamping (0.0-1.0)
   - Test validation errors
   - Aim for 100% coverage

CODE PATTERNS TO FOLLOW:
- Use `from dataclasses import dataclass` for state objects
- Use `from datetime import datetime, timedelta` for time tracking
- Use `import logging; logger = logging.getLogger(__name__)` for logging
- Use `from typing import Optional, Dict, Tuple` for type hints
- Follow existing patterns in src/matching/book_matcher.py
- Use pytest fixtures for common test data
- Use `@pytest.mark.asyncio` for async tests if needed

EXAMPLE STRUCTURE:

# pause_detector.py
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)

@dataclass
class ListeningSession:
    user_id: int
    book_id: str
    last_update: datetime
    last_progress: float
    last_sync: Optional[datetime] = None

class PauseDetector:
    def __init__(
        self,
        inactivity_threshold: int = 120,  # seconds
        progress_delta_threshold: float = 0.05,  # 5%
        min_sync_interval: int = 60,  # seconds
    ):
        self.inactivity_threshold = inactivity_threshold
        self.progress_delta_threshold = progress_delta_threshold
        self.min_sync_interval = min_sync_interval
        self.sessions: Dict[str, ListeningSession] = {}
    
    def should_sync(
        self,
        user_id: int,
        book_id: str,
        current_progress: float,
        is_finished: bool = False
    ) -> Tuple[bool, str]:
        """
        Determine if progress should be synced.
        
        Returns:
            Tuple of (should_sync: bool, reason: str)
        """
        # Implementation here
        pass

# progress_converter.py
from typing import Optional
import logging

logger = logging.getLogger(__name__)

class ProgressConverter:
    @staticmethod
    def time_to_percentage(
        current_time: float,
        total_duration: float
    ) -> float:
        """
        Convert time in seconds to progress percentage.
        
        Args:
            current_time: Current playback position in seconds
            total_duration: Total audiobook duration in seconds
            
        Returns:
            Progress percentage (0.0-1.0)
            
        Raises:
            ValueError: If duration is zero or negative
        """
        if total_duration <= 0:
            raise ValueError(f"Invalid duration: {total_duration}")
        
        if current_time < 0:
            current_time = 0
        
        percentage = current_time / total_duration
        return min(max(percentage, 0.0), 1.0)  # Clamp to 0.0-1.0

REQUIREMENTS:
- Follow AGENTS.md code style (Black formatting, type hints, docstrings)
- Write tests FIRST, then implementation (TDD)
- Ensure all tests pass before completion
- Run: pytest tests/unit/test_pause_detector.py tests/unit/test_progress_converter.py -v
- Run: black src/sync/ tests/unit/test_*.py
- Run: flake8 src/sync/ tests/unit/test_*.py --max-line-length=88
- Aim for 95%+ test coverage

WHEN COMPLETE:
- Report test results (number of tests, coverage %)
- List any edge cases or limitations discovered
- DO NOT modify MASTER_TODO.md (will be updated later)
```

---

## 📁 Task 2: ProgressSyncer (Agent 2)

### Prompt for Agent 2

```
You are implementing the ProgressSyncer module for an Audiobookshelf to BookWyrm sync service.

CONTEXT:
- Project root: /home/twebb/code/audiobook-storygraph
- Python 3.11+, async/await pattern
- Follow existing code patterns in src/matching/ and src/bookwyrm/
- Use Pydantic for data models
- Write comprehensive tests with pytest-asyncio

YOUR TASKS:

1. CREATE src/sync/progress_syncer.py:
   - Implement ProgressSyncer class
   - Orchestrate entire sync flow:
     * Use BookMatcher to match ABS book to BookWyrm book
     * Use PauseDetector to determine when to sync
     * Use ProgressConverter to convert time to percentage
     * Call BookWyrmClient to update progress
     * Update database SyncState
   - Handle auto-add based on confidence thresholds
   - Implement idempotency (track last sync state)
   - Implement conflict resolution (last-write-wins)
   - Add retry logic with exponential backoff
   - Handle start/finish events specially
   - Comprehensive logging for all operations
   - Type hints on all functions

2. CREATE tests/unit/test_progress_syncer.py:
   - Test successful sync flow (40+ tests)
   - Test auto-add with high confidence
   - Test manual review suggestion with medium confidence
   - Test skip with low confidence
   - Test idempotency (don't sync same progress twice)
   - Test conflict resolution
   - Test error handling and retries
   - Test start event handling
   - Test finish event handling
   - Mock all dependencies (BookMatcher, BookWyrmClient, Database)
   - Aim for 95%+ coverage

CODE PATTERNS TO FOLLOW:
- Use `from src.matching import BookMatcher` for book matching
- Use `from src.bookwyrm.client import BookWyrmClient` for BookWyrm API
- Use `from src.sync.pause_detector import PauseDetector` for pause detection
- Use `from src.sync.progress_converter import ProgressConverter` for conversion
- Use `from src.database.models import SyncState, BookMapping` for database
- Use `from sqlalchemy.ext.asyncio import AsyncSession` for database sessions
- Follow existing patterns in src/bookwyrm/client.py
- Use pytest fixtures and mocks extensively
- Use `@pytest.mark.asyncio` for async tests

EXAMPLE STRUCTURE:

# progress_syncer.py
import logging
from datetime import datetime
from typing import Dict, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession

from src.matching import BookMatcher
from src.bookwyrm.client import BookWyrmClient
from src.sync.pause_detector import PauseDetector
from src.sync.progress_converter import ProgressConverter
from src.database.models import SyncState, BookMapping
from src.utils.retry import retry_async

logger = logging.getLogger(__name__)

class ProgressSyncer:
    def __init__(
        self,
        bookwyrm_client: BookWyrmClient,
        book_matcher: BookMatcher,
        pause_detector: PauseDetector,
        db_session: AsyncSession,
        auto_add_threshold: float = 0.90,
    ):
        self.bookwyrm_client = bookwyrm_client
        self.book_matcher = book_matcher
        self.pause_detector = pause_detector
        self.db_session = db_session
        self.auto_add_threshold = auto_add_threshold
        self.progress_converter = ProgressConverter()
    
    async def sync_progress(
        self,
        user_id: int,
        abs_book: Dict[str, Any],
        current_time: float,
        duration: float,
        is_finished: bool = False,
    ) -> bool:
        """
        Sync progress from Audiobookshelf to BookWyrm.
        
        Args:
            user_id: User ID
            abs_book: Audiobookshelf book metadata dict
            current_time: Current playback position (seconds)
            duration: Total audiobook duration (seconds)
            is_finished: Whether book is marked as finished
            
        Returns:
            True if sync was successful, False otherwise
        """
        try:
            # 1. Convert progress to percentage
            progress = self.progress_converter.time_to_percentage(
                current_time, duration
            )
            
            # 2. Check if we should sync (pause detection)
            should_sync, reason = self.pause_detector.should_sync(
                user_id=user_id,
                book_id=abs_book.get("id"),
                current_progress=progress,
                is_finished=is_finished,
            )
            
            if not should_sync:
                logger.debug(f"Skipping sync: {reason}")
                return False
            
            # 3. Get or create book mapping
            mapping = await self._get_or_create_mapping(user_id, abs_book)
            
            if not mapping:
                logger.warning(f"No mapping found for book: {abs_book.get('title')}")
                return False
            
            # 4. Check idempotency (avoid duplicate syncs)
            if await self._is_duplicate_sync(user_id, mapping.bookwyrm_book_id, progress):
                logger.debug("Skipping duplicate sync")
                return False
            
            # 5. Sync to BookWyrm
            if is_finished:
                success = await self._sync_finished(mapping.bookwyrm_book_id)
            else:
                success = await self._sync_progress(mapping.bookwyrm_book_id, progress)
            
            # 6. Update sync state in database
            if success:
                await self._update_sync_state(user_id, mapping.bookwyrm_book_id, progress)
            
            return success
            
        except Exception as e:
            logger.error(f"Error syncing progress: {e}")
            return False
    
    async def _get_or_create_mapping(
        self, user_id: int, abs_book: Dict[str, Any]
    ) -> Optional[BookMapping]:
        """Get existing mapping or create new one via BookMatcher."""
        # Check database first
        # If not found, use BookMatcher to find match
        # If high confidence, auto-add
        # If medium confidence, log for manual review
        # If low confidence, skip
        pass

EXAMPLE TEST STRUCTURE:

# test_progress_syncer.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from src.sync.progress_syncer import ProgressSyncer
from src.matching import MatchResult, MatchStrategy
from src.matching.confidence import ConfidenceLevel, ConfidenceScore
from src.database.models import BookMapping, SyncState

@pytest.fixture
def mock_bookwyrm_client():
    client = MagicMock()
    client.update_reading_progress = AsyncMock(return_value=True)
    client.mark_as_finished = AsyncMock(return_value=True)
    return client

@pytest.fixture
def mock_book_matcher():
    matcher = MagicMock()
    matcher.match_book = AsyncMock()
    return matcher

@pytest.fixture
def mock_pause_detector():
    detector = MagicMock()
    detector.should_sync = MagicMock(return_value=(True, "progress_delta"))
    return detector

@pytest.fixture
def mock_db_session():
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    return session

@pytest.fixture
def syncer(mock_bookwyrm_client, mock_book_matcher, mock_pause_detector, mock_db_session):
    return ProgressSyncer(
        bookwyrm_client=mock_bookwyrm_client,
        book_matcher=mock_book_matcher,
        pause_detector=mock_pause_detector,
        db_session=mock_db_session,
    )

@pytest.mark.asyncio
async def test_should_sync_progress_successfully(syncer, mock_book_matcher):
    # Setup
    abs_book = {"id": "123", "title": "Dune", "author": "Frank Herbert"}
    
    # Mock successful match with high confidence
    match_result = MatchResult(
        success=True,
        book_id=456,
        confidence=ConfidenceScore(
            score=0.99,
            level=ConfidenceLevel.VERY_HIGH,
            strategy="isbn_exact",
            details={},
            action="auto_add"
        ),
        strategy=MatchStrategy.ISBN_EXACT,
        candidates=[],
        timestamp=datetime.utcnow()
    )
    mock_book_matcher.match_book.return_value = match_result
    
    # Execute
    result = await syncer.sync_progress(
        user_id=1,
        abs_book=abs_book,
        current_time=3600,
        duration=7200,
        is_finished=False
    )
    
    # Assert
    assert result is True
    syncer.bookwyrm_client.update_reading_progress.assert_called_once()

REQUIREMENTS:
- Follow AGENTS.md code style (Black formatting, type hints, docstrings)
- Write tests FIRST, then implementation (TDD)
- Use mocks for ALL dependencies (BookMatcher, BookWyrmClient, Database)
- Ensure all tests pass before completion
- Run: pytest tests/unit/test_progress_syncer.py -v
- Run: black src/sync/ tests/unit/test_progress_syncer.py
- Run: flake8 src/sync/ tests/unit/test_progress_syncer.py --max-line-length=88
- Aim for 95%+ test coverage

IMPORTANT:
- PauseDetector and ProgressConverter will be created by another agent
- Import them but DON'T modify their files
- If you need to test integration, use mocks for PauseDetector

WHEN COMPLETE:
- Report test results (number of tests, coverage %)
- List any integration points that need attention
- DO NOT modify MASTER_TODO.md (will be updated later)
```

---

## 📁 Task 3: Integration & Module Initialization (Main Agent)

After both agents complete:

1. CREATE `src/sync/__init__.py`:
```python
"""
Progress synchronization module for Audiobookshelf to BookWyrm sync.

Provides real-time progress syncing with pause detection and intelligent matching.
"""

from src.sync.pause_detector import PauseDetector, ListeningSession
from src.sync.progress_converter import ProgressConverter
from src.sync.progress_syncer import ProgressSyncer

__all__ = [
    "PauseDetector",
    "ListeningSession",
    "ProgressConverter",
    "ProgressSyncer",
]
```

2. RUN integration tests:
```bash
pytest tests/unit/test_pause_detector.py \
       tests/unit/test_progress_converter.py \
       tests/unit/test_progress_syncer.py -v
```

3. RUN code quality checks:
```bash
black src/sync/ tests/unit/test_*.py
flake8 src/sync/ tests/unit/test_*.py --max-line-length=88 --extend-ignore=E203,W503
mypy src/sync/
```

4. UPDATE `MASTER_TODO.md` to mark Phase 6 complete

5. CREATE `docs/PHASE6_COMPLETION_SUMMARY.md`

---

## 🎯 Success Criteria

- [ ] PauseDetector implemented with 95%+ coverage
- [ ] ProgressConverter implemented with 100% coverage
- [ ] ProgressSyncer implemented with 95%+ coverage
- [ ] All tests passing (100+ total tests expected)
- [ ] Black formatting applied to all files
- [ ] flake8 linting passes with zero errors
- [ ] Type hints validated with mypy
- [ ] Integration between modules works correctly
- [ ] MASTER_TODO.md updated
- [ ] Phase 6 completion summary created

---

## ⚠️ Important Notes

### For Agent 1 (PauseDetector + ProgressConverter):
- Focus on simple, testable logic
- PauseDetector tracks state in memory (dict)
- Use datetime for time tracking
- No database access needed in these modules
- Conservative defaults (2min inactivity, 5% delta, 60s interval)

### For Agent 2 (ProgressSyncer):
- This is the main orchestrator - complex logic
- Must coordinate all other modules
- Extensive mocking required in tests
- Database operations need transaction handling
- Retry logic for BookWyrm API calls
- Comprehensive error handling

### Coordination:
- Agent 1 creates simple utility modules
- Agent 2 imports and uses Agent 1's modules
- No file conflicts - agents work on separate files
- Main agent integrates and tests everything together

---

## 📊 Estimated Effort

- **Agent 1**: 2-3 hours (simpler modules, ~80-100 tests)
- **Agent 2**: 3-4 hours (complex orchestration, ~50-60 tests)
- **Integration**: 1 hour (main agent ties everything together)
- **Total**: 6-8 hours for complete Phase 6

---

## 🚀 Execution Plan

1. **Launch Agent 1** with first prompt (PauseDetector + ProgressConverter)
2. **Launch Agent 2** with second prompt (ProgressSyncer) - can run in parallel
3. **Wait for completion** of both agents
4. **Main agent integrates** - create `__init__.py`, run all tests, update docs
5. **Verify success** - all tests pass, coverage meets targets
6. **Mark Phase 6 complete** in MASTER_TODO.md

---

**Ready to execute Phase 6 with parallel subagents!**

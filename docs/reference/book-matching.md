# Book Matching Strategy

## Problem: False Positives

70% confidence causes wrong matches. Use tiered approach instead.

## Confidence Thresholds

- **95%+**: Auto-add (ISBN/ASIN exact match)
- **90-94%**: Auto-add with logging (high fuzzy match)
- **80-89%**: Flag for manual review (medium confidence)
- **<80%**: Skip with warning (too low)

## Manual Mapping Escape Hatch

Not all books will auto-match - provide manual override:

- API endpoints for creating/updating mappings
- List unmatched books
- Search suggestions from BookWyrm
- Simple web UI for management

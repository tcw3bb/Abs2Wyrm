"""
Application-wide constants for the Audiobook Storygraph sync service.

This module centralizes all magic numbers and configuration values used throughout
the codebase to improve maintainability and prevent inconsistencies.
"""

# ==============================================================================
# Book Matching Constants
# ==============================================================================
# These constants control the confidence thresholds for automatic book matching
# between Audiobookshelf and BookWyrm.

# Minimum confidence score (0.0-1.0) required to automatically add a book mapping
# without manual review. Matches above this threshold are considered highly reliable.
CONFIDENCE_AUTO_ADD_THRESHOLD = 0.90

# Minimum confidence score (0.0-1.0) for flagging a potential match for manual review.
# Matches between this threshold and AUTO_ADD_THRESHOLD require user confirmation.
CONFIDENCE_MANUAL_REVIEW_THRESHOLD = 0.80

# Confidence score assigned when books match by ISBN (nearly perfect match)
ISBN_MATCH_CONFIDENCE = 0.99

# Confidence score assigned when books match by ASIN (Amazon Standard Identification Number)
ASIN_MATCH_CONFIDENCE = 0.98

# Multiplier applied to confidence score when matching by title only (no ISBN/ASIN).
# Title-only matches are less reliable due to variations in formatting/editions.
TITLE_ONLY_PENALTY = 0.90


# ==============================================================================
# Sync Detection Constants
# ==============================================================================
# These constants control progress synchronization behavior between services.

# Maximum difference (0.0-1.0) between progress values to consider them duplicates.
# Used to prevent redundant syncs when progress hasn't meaningfully changed.
# Example: 0.5001 and 0.5009 would be considered duplicates with tolerance of 0.001.
DUPLICATE_PROGRESS_TOLERANCE = 0.001


# ==============================================================================
# Circuit Breaker Constants
# ==============================================================================
# Circuit breaker pattern protects against cascading failures by temporarily
# disabling requests to failing services.

# Number of consecutive failures before the circuit breaker opens (stops requests).
# Once open, requests will fail fast without attempting to contact the service.
DEFAULT_CIRCUIT_BREAKER_THRESHOLD = 5

# Time in seconds to wait before attempting to close the circuit breaker after it opens.
# After this timeout, the next request will test if the service has recovered.
DEFAULT_CIRCUIT_BREAKER_TIMEOUT = 60.0


# ==============================================================================
# Rate Limiter Constants
# ==============================================================================
# Token bucket rate limiter prevents overwhelming external APIs with too many requests.

# Maximum number of tokens in the bucket (burst capacity).
# Each request consumes one token. This allows brief bursts of up to 30 requests.
BOOKWYRM_RATE_LIMIT_CAPACITY = 30

# Rate at which tokens are added back to the bucket (tokens per second).
# 0.5 tokens/second = 1 token every 2 seconds = ~30 requests per minute sustained rate.
BOOKWYRM_RATE_LIMIT_REFILL_RATE = 0.5

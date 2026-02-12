"""
Progress conversion utilities for Audiobookshelf to BookWyrm sync.

Converts time-based progress (seconds) to percentage-based progress (0.0-1.0)
for BookWyrm compatibility.
"""

import logging

logger = logging.getLogger(__name__)


class ProgressConverter:
    """
    Convert audiobook progress between time and percentage formats.

    BookWyrm uses percentage-based progress (0.0-1.0), while Audiobookshelf
    uses time-based progress (current_time/duration in seconds).
    """

    @staticmethod
    def time_to_percentage(current_time: float, total_duration: float) -> float:
        """
        Convert time in seconds to progress percentage.

        Args:
            current_time: Current playback position in seconds.
            total_duration: Total audiobook duration in seconds.

        Returns:
            Progress percentage (0.0-1.0), clamped to valid range.

        Raises:
            ValueError: If total_duration is zero or negative.

        Examples:
            >>> ProgressConverter.time_to_percentage(1800, 3600)
            0.5
            >>> ProgressConverter.time_to_percentage(3600, 3600)
            1.0
            >>> ProgressConverter.time_to_percentage(0, 3600)
            0.0
        """
        # Validate duration
        if total_duration <= 0:
            raise ValueError(f"Invalid duration: {total_duration}")

        # Clamp current_time to non-negative
        if current_time < 0:
            logger.warning(f"Negative current_time ({current_time}) clamped to 0")
            current_time = 0

        # Calculate percentage
        percentage = current_time / total_duration

        # Clamp to valid range [0.0, 1.0]
        clamped = min(max(percentage, 0.0), 1.0)

        # Log if clamping occurred
        if clamped != percentage:
            logger.debug(f"Progress {percentage:.4f} clamped to {clamped:.4f}")

        return clamped

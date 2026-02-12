"""
Unit tests for ProgressConverter.

Tests time-to-percentage conversion with edge cases and validation.
"""

import pytest

from src.sync.progress_converter import ProgressConverter


class TestTimeToPercentage:
    """Test basic time-to-percentage conversion."""

    def test_should_convert_zero_progress(self) -> None:
        """Test conversion of zero progress."""
        result = ProgressConverter.time_to_percentage(0.0, 3600.0)
        assert result == 0.0

    def test_should_convert_half_progress(self) -> None:
        """Test conversion of 50% progress."""
        result = ProgressConverter.time_to_percentage(1800.0, 3600.0)
        assert result == 0.5

    def test_should_convert_full_progress(self) -> None:
        """Test conversion of 100% progress."""
        result = ProgressConverter.time_to_percentage(3600.0, 3600.0)
        assert result == 1.0

    def test_should_convert_quarter_progress(self) -> None:
        """Test conversion of 25% progress."""
        result = ProgressConverter.time_to_percentage(900.0, 3600.0)
        assert result == 0.25

    def test_should_convert_three_quarter_progress(self) -> None:
        """Test conversion of 75% progress."""
        result = ProgressConverter.time_to_percentage(2700.0, 3600.0)
        assert result == 0.75

    def test_should_handle_decimal_values(self) -> None:
        """Test conversion with decimal values."""
        result = ProgressConverter.time_to_percentage(1234.56, 3600.0)
        expected = 1234.56 / 3600.0
        assert abs(result - expected) < 0.0001

    def test_should_handle_large_durations(self) -> None:
        """Test conversion with large audiobook durations (10+ hours)."""
        # 10 hour audiobook
        total_duration = 36000.0
        current_time = 18000.0  # 5 hours
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        assert result == 0.5

    def test_should_handle_very_short_durations(self) -> None:
        """Test conversion with very short durations."""
        result = ProgressConverter.time_to_percentage(5.0, 10.0)
        assert result == 0.5

    def test_should_round_to_reasonable_precision(self) -> None:
        """Test that result is not overly precise."""
        result = ProgressConverter.time_to_percentage(1.0, 3.0)
        # Should be close to 0.333...
        assert 0.333 <= result <= 0.334


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_should_raise_error_for_zero_duration(self) -> None:
        """Test that zero duration raises ValueError."""
        with pytest.raises(ValueError, match="Invalid duration"):
            ProgressConverter.time_to_percentage(100.0, 0.0)

    def test_should_raise_error_for_negative_duration(self) -> None:
        """Test that negative duration raises ValueError."""
        with pytest.raises(ValueError, match="Invalid duration"):
            ProgressConverter.time_to_percentage(100.0, -3600.0)

    def test_should_handle_negative_current_time(self) -> None:
        """Test that negative current time is clamped to 0."""
        result = ProgressConverter.time_to_percentage(-100.0, 3600.0)
        assert result == 0.0

    def test_should_clamp_to_zero_minimum(self) -> None:
        """Test that result is clamped to 0.0 minimum."""
        # Large negative time should still clamp to 0
        result = ProgressConverter.time_to_percentage(-9999.0, 3600.0)
        assert result == 0.0

    def test_should_clamp_to_one_maximum(self) -> None:
        """Test that result is clamped to 1.0 maximum."""
        result = ProgressConverter.time_to_percentage(7200.0, 3600.0)
        assert result == 1.0

    def test_should_handle_current_time_exceeds_duration(self) -> None:
        """Test handling when current time exceeds total duration."""
        result = ProgressConverter.time_to_percentage(5000.0, 3600.0)
        assert result == 1.0

    def test_should_handle_float_overflow_protection(self) -> None:
        """Test protection against float overflow."""
        # Very large numbers
        result = ProgressConverter.time_to_percentage(1e15, 1e15)
        assert result == 1.0

    def test_should_handle_very_small_numbers(self) -> None:
        """Test handling of very small fractional values."""
        result = ProgressConverter.time_to_percentage(0.001, 1.0)
        assert 0.0 <= result <= 0.01

    def test_should_handle_just_below_100_percent(self) -> None:
        """Test progress just below 100%."""
        result = ProgressConverter.time_to_percentage(3599.9, 3600.0)
        assert 0.999 <= result < 1.0

    def test_should_handle_just_above_0_percent(self) -> None:
        """Test progress just above 0%."""
        result = ProgressConverter.time_to_percentage(0.1, 3600.0)
        assert 0.0 < result <= 0.001


class TestValidation:
    """Test input validation and error messages."""

    def test_should_include_value_in_error_message(self) -> None:
        """Test that error message includes the invalid value."""
        with pytest.raises(ValueError) as exc_info:
            ProgressConverter.time_to_percentage(100.0, -500.0)
        assert "-500" in str(exc_info.value)

    def test_should_validate_duration_before_calculation(self) -> None:
        """Test that duration is validated before any calculation."""
        with pytest.raises(ValueError):
            ProgressConverter.time_to_percentage(0.0, 0.0)

    def test_should_accept_integer_inputs(self) -> None:
        """Test that integer inputs work correctly."""
        result = ProgressConverter.time_to_percentage(1800, 3600)
        assert result == 0.5

    def test_should_accept_mixed_int_float_inputs(self) -> None:
        """Test that mixed int/float inputs work."""
        result1 = ProgressConverter.time_to_percentage(1800, 3600.0)
        result2 = ProgressConverter.time_to_percentage(1800.0, 3600)
        assert result1 == 0.5
        assert result2 == 0.5


class TestRealWorldScenarios:
    """Test real-world audiobook scenarios."""

    def test_should_handle_typical_audiobook_progress(self) -> None:
        """Test typical audiobook listening scenario."""
        # 12 hour audiobook, listened to 3 hours
        total_duration = 43200.0  # 12 hours in seconds
        current_time = 10800.0  # 3 hours in seconds
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        assert result == 0.25

    def test_should_handle_short_story_collection(self) -> None:
        """Test short story/podcast duration."""
        # 30 minute story, 15 minutes in
        total_duration = 1800.0
        current_time = 900.0
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        assert result == 0.5

    def test_should_handle_epic_audiobook(self) -> None:
        """Test very long audiobook (40+ hours)."""
        # Brandon Sanderson length audiobook
        total_duration = 144000.0  # 40 hours
        current_time = 72000.0  # 20 hours
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        assert result == 0.5

    def test_should_handle_almost_finished(self) -> None:
        """Test scenario where user is almost done listening."""
        # 10 hour book, 9 hours 55 minutes in
        total_duration = 36000.0
        current_time = 35700.0
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        expected = 35700.0 / 36000.0
        assert abs(result - expected) < 0.0001
        assert result > 0.99

    def test_should_handle_just_started(self) -> None:
        """Test scenario where user just started listening."""
        # 8 hour book, 2 minutes in
        total_duration = 28800.0
        current_time = 120.0
        result = ProgressConverter.time_to_percentage(current_time, total_duration)
        expected = 120.0 / 28800.0
        assert abs(result - expected) < 0.0001
        assert result < 0.01

"""
Test date conversion functionality.

Verifies that timestamp_ms_to_date() correctly converts millisecond timestamps
to YYYY-MM-DD format.
"""

from src.utils.date_utils import timestamp_ms_to_date


def test_timestamp_conversion():
    """Test timestamp to date conversion."""
    
    # Test valid timestamp (2022-11-10)
    result = timestamp_ms_to_date(1668120083771)
    print(f"✓ Valid timestamp: {result}")
    assert result == "2022-11-10", f"Expected '2022-11-10', got '{result}'"
    
    # Test None input
    result = timestamp_ms_to_date(None)
    print(f"✓ None input: {result}")
    assert result is None, f"Expected None, got '{result}'"
    
    # Test zero timestamp
    result = timestamp_ms_to_date(0)
    print(f"✓ Zero timestamp: {result}")
    assert result is None, f"Expected None, got '{result}'"
    
    # Test recent timestamp (2026-02-17)
    result = timestamp_ms_to_date(1771315200000)
    print(f"✓ Recent timestamp: {result}")
    assert result == "2026-02-17", f"Expected '2026-02-17', got '{result}'"
    
    print("\n✅ All date conversion tests passed!")


if __name__ == "__main__":
    test_timestamp_conversion()

import pytest

from sigforge.application.timeframe import resolve_horizon, validate_timeframe


def test_resolve_horizon_scales_by_timeframe():
    assert resolve_horizon(12, "1h") == 12
    assert resolve_horizon(12, "15m") == 9
    assert resolve_horizon(12, "1d") == 24


def test_validate_timeframe_rejects_unknown():
    with pytest.raises(ValueError, match="timeframe"):
        validate_timeframe("2h")

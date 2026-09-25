import pytest

from sigforge.layer2_forecast.forecast_artifact import (
    forecast_fingerprint,
    input_fingerprint,
    validate_no_trading_semantics,
)

ROWS = [[1700000000000, 100.0], [1700003600000, 101.0], [1700007200000, 99.5]]


def _fp(as_of="2026-08-20T22:00:00Z", avail="2026-08-20T23:00:00Z", rows=ROWS):
    return input_fingerprint(
        symbol="BTCUSDT",
        venue="Binance Futures",
        as_of=as_of,
        availability_boundary=avail,
        frequency="1h",
        input_window_start="2025-08-20T22:00:00Z",
        input_window_end="2026-08-20T22:00:00Z",
        rows=rows,
    )


def test_input_fingerprint_deterministic():
    assert _fp() == _fp()


def test_input_fingerprint_sensitivity():
    base = _fp()
    assert base != _fp(as_of="2026-08-19T22:00:00Z")
    assert base != _fp(avail="2026-08-20T23:30:00Z")
    assert base != _fp(rows=ROWS[:-1])
    assert base != _fp(rows=[[1700000000000, 100.1]] + ROWS[1:])


def test_forecast_fingerprint_self_excluding_and_sensitive():
    art = {
        "forecast_id": "f1",
        "model_id": "timesfm",
        "model_version": "2.5",
        "checkpoint_identity": "google/timesfm-2.5-200m-pytorch",
        "as_of": "2026-08-20T22:00:00Z",
        "data_availability_timestamp": "2026-08-20T23:00:00Z",
        "symbol": "BTCUSDT",
        "venue": "Binance Futures",
        "input_window": {"start": "2025-08-20T22:00:00Z", "end": "2026-08-20T22:00:00Z"},
        "forecast_horizon": 24,
        "forecast_frequency": "1h",
        "forecast_value": 101234.5,
        "forecast_direction": "up",
        "uncertainty": {"q10": 99000.0, "q90": 103000.0},
        "forecast_path": [100500.0, 101000.0, 101234.5],
        "input_fingerprint": _fp(),
        "created_at": "2026-09-25T00:00:00Z",
    }
    fp1 = forecast_fingerprint(art)
    fp2 = forecast_fingerprint(art)
    assert fp1 == fp2
    changed = dict(art, forecast_value=art["forecast_value"] + 1.0)
    assert forecast_fingerprint(changed) != fp1
    with pytest.raises(ValueError):
        forecast_fingerprint({**art, "forecast_fingerprint": fp1})


def test_forbidden_trading_semantics_fail_closed():
    with pytest.raises(ValueError):
        validate_no_trading_semantics({"position": 1})
    validate_no_trading_semantics({"forecast_value": 1.0})

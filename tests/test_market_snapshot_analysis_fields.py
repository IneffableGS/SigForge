from __future__ import annotations

from datetime import datetime, timezone

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def test_market_snapshot_backward_compatible_without_analysis_fields():
    snapshot = MarketSnapshot(symbol="BTC/USDT", ohlcv=[])
    assert snapshot.analysis_venue is None
    assert snapshot.captured_at is None


def test_market_snapshot_accepts_analysis_venue_and_captured_at():
    captured = datetime(2026, 7, 19, 12, 0, tzinfo=timezone.utc)
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        analysis_venue="binance_mainnet",
        captured_at=captured,
        ohlcv=[
            OHLCVBar(
                timestamp=1_700_000_000_000,
                open=100.0,
                high=101.0,
                low=99.0,
                close=100.5,
                volume=10.0,
            )
        ],
    )
    assert snapshot.analysis_venue == "binance_mainnet"
    assert snapshot.captured_at == captured

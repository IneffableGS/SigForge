"""I6: constructor-recorded market identity on CcxtOHLCVSource (offline)."""

from __future__ import annotations

from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource


def test_default_records_spot_identity() -> None:
    src = CcxtOHLCVSource(exchange=object())
    assert src.market_type == "spot"


def test_explicit_records_futures_identity() -> None:
    src = CcxtOHLCVSource(exchange=object(), default_type="future")
    assert src.market_type == "future"


def test_identity_enables_conflict_detection() -> None:
    src = CcxtOHLCVSource(exchange=object())
    assert getattr(src, "market_type", None) == "spot"


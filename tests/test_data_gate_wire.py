from __future__ import annotations

from sigforge.application.data_gate import DataGatePath
from sigforge.application.layer_health import check_l1_data
from sigforge.core.config.settings import DataGateSettings, LayerHealthSettings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar


def _bars(n: int = 30) -> list[OHLCVBar]:
    out: list[OHLCVBar] = []
    p = 100.0
    for i in range(n):
        p += 1.0
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=p - 0.5,
                high=p + 1,
                low=p - 1,
                close=p,
                volume=10.0,
            )
        )
    return out


def _vision_451_snapshot() -> MarketSnapshot:
    """Vision spot OHLCV + funding 451 — same facts as Task 1 gate fixtures."""
    return MarketSnapshot(
        symbol="BTC/USDT",
        ohlcv=_bars(),
        funding_rate=None,
        open_interest=1_000_000.0,
        onchain={"status": "available", "btc_dominance_pct": 52.0},
        metadata={
            "sources": {
                "ohlcv": {"source": "binance_vision_spot_ohlcv"},
                "funding": {"error": "Client error '451 '"},
                "open_interest": {"source": "binance"},
                "onchain": {"source": "derived"},
            }
        },
    )


def test_check_l1_analyze_ok_with_451_funding():
    snap = _vision_451_snapshot()
    check = check_l1_data(
        snap,
        LayerHealthSettings(enabled=True),
        mode="testnet",
        path=DataGatePath.ANALYZE,
        data_gate_settings=DataGateSettings(enabled=True),
    )
    assert check.ok is True
    assert check.details["data_gate"]["abort_analyze"] is False
    assert "451" not in check.message or "禁止" not in check.message
    assert snap.metadata["data_gate"]["path"] == "analyze"
    assert "core_score" in snap.metadata["data_quality"]
    assert "context_score" in snap.metadata["data_quality"]


def test_check_l1_trade_open_live_ok_with_block_verdict():
    """trade_open soft-block must keep data layer ok so closes can reach publish gate."""
    snap = _vision_451_snapshot()
    check = check_l1_data(
        snap,
        LayerHealthSettings(enabled=True),
        mode="live",
        path=DataGatePath.TRADE_OPEN,
        data_gate_settings=DataGateSettings(enabled=True),
    )
    assert check.ok is True
    assert check.details["data_gate"]["verdict"] == "block"
    assert snap.metadata["data_gate"]["verdict"] == "block"

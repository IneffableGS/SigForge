from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_factor.rank import rank_panel
from sigforge.layer2_factor.registry import (
    apply_volume_rank_cs,
    compute_derivatives,
    compute_forward_returns,
    compute_technical,
    zscore_cross_section,
)
from sigforge.layer1_data.models import MarketSnapshot


def _bars(n: int, *, start: float = 100.0, step: float = 1.0) -> list[OHLCVBar]:
    out: list[OHLCVBar] = []
    price = start
    for i in range(n):
        out.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=1000 + i,
            )
        )
        price += step
    return out


def test_compute_technical_momentum():
    bars = _bars(200, step=0.5)
    fac = compute_technical(bars, timeframe="1h")
    assert fac["return_7d"] > 0
    assert 0 <= fac["rsi_14"] <= 1


def test_volume_rank_cs_percentile():
    panel = {
        "A/USDT": {"volume_ratio": 1.0},
        "B/USDT": {"volume_ratio": 2.0},
        "C/USDT": {"volume_ratio": 3.0},
    }
    apply_volume_rank_cs(panel, {"A/USDT": 1e6, "B/USDT": 2e6, "C/USDT": 3e6})
    assert panel["A/USDT"]["volume_rank_cs"] == 0.0
    assert panel["C/USDT"]["volume_rank_cs"] == 1.0


def test_rank_panel_orders_by_score():
    panel = {
        "AAA/USDT": {"return_7d": 0.10, "volume_ratio": 1.2},
        "BBB/USDT": {"return_7d": 0.02, "volume_ratio": 0.8},
        "CCC/USDT": {"return_7d": 0.20, "volume_ratio": 1.0},
    }
    result = rank_panel(
        panel,
        weights={"return_7d": 1.0, "volume_ratio": 0.1},
        profile="universe_momentum",
        ts="t0",
        timeframe="1h",
        top=2,
    )
    assert len(result.rows) == 2
    assert result.rows[0].symbol == "CCC/USDT"


def test_compute_derivatives_from_snapshot():
    snap = MarketSnapshot(
        symbol="BTC/USDT",
        funding_rate=0.0002,
        derivatives={"long_short_ratio": 1.1, "liquidation_heatmap_bias": "short_squeeze_risk"},
    )
    fac = compute_derivatives(snap)
    assert fac["funding_rate"] == 0.0002
    assert abs(fac["long_short_ratio"] - 0.1) < 1e-9
    assert fac["liq_bias"] == 0.5


def test_forward_returns_from_bars():
    bars = _bars(50, step=1.0)
    fwd = compute_forward_returns(bars, timeframe="1h", horizons=["4h"])
    assert "4h" in fwd
    assert fwd["4h"] > 0


def test_zscore_cross_section():
    z = zscore_cross_section({"a": 1.0, "b": 2.0, "c": 3.0})
    assert z["a"] < z["c"]

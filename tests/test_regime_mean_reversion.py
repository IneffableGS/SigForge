from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer7_evolution.research.regime_mean_reversion import (
    align_funding,
    build_regime_mr_hypotheses,
    evaluate_cell,
    load_panel_bars,
    time_cluster_bootstrap_mean_ci,
)


def _bars(n: int, slope: float = 0.0) -> list[OHLCVBar]:
    bars = []
    price = 100.0
    for i in range(n):
        price += slope
        bars.append(
            OHLCVBar(
                timestamp=1780000000000 + i * 4 * 3600_000,
                open=price,
                high=price * 1.001,
                low=price * 0.999,
                close=price,
                volume=1000.0,
            )
        )
    return bars


def test_wave2a_hypothesis_matrix_validates() -> None:
    hypotheses = build_regime_mr_hypotheses(
        horizon=12,
        symbols=("SOL/USDT",),
        timeframe="1h",
        research_window="2020/2026",
    )
    assert len(hypotheses) == 9
    for h in hypotheses:
        ok, reasons = h.validate()
        assert ok is True, (h.hypothesis_id, reasons)
    ids = {h.hypothesis_id for h in hypotheses}
    assert "W2A-MR-RANG" in ids
    assert "W2A-MR-RANG-L" in ids
    assert "W2A-MR-HVOL-S" in ids


@pytest.mark.skipif(
    not Path("data/ohlcv_history_phase13.db").exists(),
    reason="requires local Phase 13 panel DB (gitignored; absent in fresh CI checkout)",
)
def test_load_panel_bars_real() -> None:
    bars = load_panel_bars("BTC/USDT")
    # The panel DB is live-updated by the Phase 13 accumulation job and only
    # grows, so assert a floor rather than a snapshot count or an upper bound.
    assert len(bars) >= 790
    ts = [b.timestamp for b in bars]
    assert ts == sorted(ts)
    assert len(set(ts)) == len(ts)


def test_align_funding_backward_fills() -> None:
    bars = _bars(10)
    # First bar starts one hour before the earliest funding timestamp.
    bars[0] = OHLCVBar(
        timestamp=1780000000000 - 3600_000,
        open=100.0,
        high=100.1,
        low=99.9,
        close=100.0,
        volume=1000.0,
    )
    funding = pd.DataFrame(
        {
            "t": pd.to_datetime(
                [1780000000000, 1780010000000, 1780020000000],
                unit="ms",
                utc=True,
            ).astype("datetime64[ms, UTC]"),
            "funding_rate": [0.0001, 0.0002, 0.0003],
        }
    )
    aligned = align_funding(bars, funding)
    assert len(aligned) == len(bars)
    # First bar is before the first funding timestamp -> None (UNKNOWN).
    assert aligned[0] is None
    # Bars after the first funding timestamp get the backward-filled rate:
    # bar 1 starts at 1780014400000 -> most recent funding is 0.0002.
    assert aligned[1] == 0.0002


def test_time_cluster_bootstrap_respects_clustering() -> None:
    from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade

    trades = [
        PanelTrade(symbol="A", timestamp=1, direction=1, regime="ranging", gross_bps=10.0, net_bps=2.0, mae_bps=1.0),
        PanelTrade(symbol="B", timestamp=1, direction=1, regime="ranging", gross_bps=10.0, net_bps=4.0, mae_bps=1.0),
        PanelTrade(symbol="A", timestamp=2, direction=1, regime="ranging", gross_bps=10.0, net_bps=6.0, mae_bps=1.0),
    ]
    low, mean, high = time_cluster_bootstrap_mean_ci(trades, seed=1)
    assert mean == 4.0
    assert low <= mean <= high


def test_evaluate_cell_on_flat_panel_is_not_certified() -> None:
    hypothesis = build_regime_mr_hypotheses(
        horizon=6,
        symbols=("A/USDT", "B/USDT"),
        timeframe="4h",
        research_window="2026/2026",
    )[0]  # W2A-MR-RANG both
    bars_by_symbol = {"A/USDT": _bars(300), "B/USDT": _bars(300)}
    funding_by_symbol = {"A/USDT": [0.0001] * 300, "B/USDT": [0.0001] * 300}
    cell = evaluate_cell(
        hypothesis=hypothesis,
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        bar_hours=4,
    )
    assert cell.certified is False
    assert "sample_count" in cell.oos
    assert cell.oos["sample_count"] >= 0

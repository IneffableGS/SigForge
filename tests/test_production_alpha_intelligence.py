"""Wave F3: regime shadow context + strategy selector shadow + portfolio advisory."""

from __future__ import annotations

import math

from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.regime_shadow import (
    apply_regime_alpha_weights,
    build_regime_shadow,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput
from sigforge.layer7_evolution.bandit.selector_shadow import (
    select_shadow_champion,
)
from sigforge.layer7_evolution.portfolio_advisory import (
    build_portfolio_advisory,
)


def _snapshot() -> MarketSnapshot:
    bars = []
    price = 100.0
    for i in range(60):
        price += 0.3 if i % 7 < 4 else -0.1
        bars.append(
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=price - 0.5,
                high=price + 1.0,
                low=price - 1.0,
                close=price,
                volume=50.0,
            )
        )
    return MarketSnapshot(symbol="BTC/USDT", ohlcv=bars)


def test_regime_shadow_disabled_returns_none() -> None:
    assert build_regime_shadow(_snapshot(), enabled=False) is None


def test_regime_shadow_enabled_produces_context() -> None:
    shadow = build_regime_shadow(_snapshot(), enabled=True)
    assert shadow is not None
    assert shadow.enabled is True
    assert shadow.source == "regime_engine_v2"
    assert shadow.dominant_regime in ("trending", "ranging", "high_volatility", "event_risk")
    assert shadow.regime_probability


def test_apply_regime_weights_fail_closed_without_shadow() -> None:
    signal = AlphaSignalInput(
        alpha_ref="ob_1",
        symbol="BTC/USDT",
        horizon=6,
        expected_edge_bps=2.5,
        composite_factor_score=1.2,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={},
        model_id="model_a",
        hypothesis_id="H01",
    )
    weighted = apply_regime_alpha_weights([signal], shadow=None)
    assert weighted == []


def test_apply_regime_weights_with_shadow() -> None:
    shadow = build_regime_shadow(_snapshot(), enabled=True)
    signal = AlphaSignalInput(
        alpha_ref="ob_1",
        symbol="BTC/USDT",
        horizon=6,
        expected_edge_bps=2.5,
        composite_factor_score=1.2,
        regime=shadow.dominant_regime,
        source="orderbook",
        evidence_fingerprints={},
        model_id="model_a",
        hypothesis_id="H01",
    )
    weighted = apply_regime_alpha_weights([signal], shadow=shadow)
    assert len(weighted) == 1
    assert weighted[0]["alpha_ref"] == "ob_1"
    assert weighted[0]["regime_weight"] > 0.0


def test_shadow_champion_selection() -> None:
    eval_results = {
        "strategy_a": {"win_rate": 0.55, "baseline_win_rate": 0.5, "samples": 120},
        "strategy_b": {"win_rate": 0.60, "baseline_win_rate": 0.5, "samples": 100},
    }
    selection = select_shadow_champion(eval_results, min_samples=50)
    assert selection is not None
    assert selection.champion_id == "strategy_b"
    assert selection.lift == 0.1


def test_shadow_champion_fail_closed_on_insufficient_samples() -> None:
    eval_results = {
        "strategy_a": {"win_rate": 0.55, "baseline_win_rate": 0.5, "samples": 10},
    }
    assert select_shadow_champion(eval_results, min_samples=50) is None
    assert select_shadow_champion({}, min_samples=50) is None


def test_portfolio_advisory_correlation_and_weights() -> None:
    report = build_portfolio_advisory(
        {
            "BTC/USDT": [0.01, -0.02, 0.03, 0.01],
            "ETH/USDT": [0.02, -0.01, 0.04, 0.02],
        },
        capital_max=1000.0,
    )
    assert report.no_data is False
    assert set(report.symbols) == {"BTC/USDT", "ETH/USDT"}
    assert "ETH/USDT" in report.correlation["BTC/USDT"]
    assert abs(sum(report.inverse_vol_weights.values()) - 1.0) < 1e-6
    assert report.concentration > 0.0
    assert all(v <= 1000.0 for v in report.allocation_advice.values())


def test_portfolio_advisory_fail_closed_single_symbol() -> None:
    report = build_portfolio_advisory(
        {"BTC/USDT": [0.01, -0.02, 0.03]},
        capital_max=1000.0,
    )
    assert report.no_data is True
    assert any("symbols" in r for r in report.reasons)

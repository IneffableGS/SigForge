"""Wave G3: alpha shadow decision comparison (read-only advisory report)."""

from __future__ import annotations

from sigforge.layer7_evolution.alpha.runtime_bridge import (
    AlphaSignalInput,
    AlphaSignalRuntimeBridge,
)
from sigforge.layer7_evolution.alpha.shadow_comparison import compare_shadow


def _input(alpha_ref: str, symbol: str = "BTC/USDT", regime: str = "trending") -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol=symbol,
        horizon=6,
        expected_edge_bps=2.5,
        composite_factor_score=1.2,
        regime=regime,
        source="orderbook",
        evidence_fingerprints={},
        model_id="model_a",
        hypothesis_id="H01",
    )


def test_compare_shadow_suggests_and_detects_effect() -> None:
    bridge = AlphaSignalRuntimeBridge()
    state = {"symbol": "BTC/USDT", "regime": "trending", "alpha_signals": []}
    comparison = compare_shadow(
        state,
        [_input("ob_1"), _input("ob_2", symbol="ETH/USDT")],
        bridge,
    )
    assert [s["alpha_ref"] for s in comparison.alpha_suggestions] == ["ob_1"]
    assert comparison.would_apply == ["ob_1"]
    assert comparison.no_effect is False


def test_compare_shadow_no_effect_when_already_applied() -> None:
    bridge = AlphaSignalRuntimeBridge()
    state = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": ["ob_1"],
    }
    comparison = compare_shadow(state, [_input("ob_1")], bridge)
    assert comparison.would_apply == []
    assert comparison.no_effect is True


def test_compare_shadow_fail_closed_without_symbol() -> None:
    bridge = AlphaSignalRuntimeBridge()
    comparison = compare_shadow({}, [_input("ob_1")], bridge)
    assert comparison.alpha_suggestions == []
    assert any("symbol" in r for r in comparison.reasons)

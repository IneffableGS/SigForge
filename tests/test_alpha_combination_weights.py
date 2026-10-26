"""Wave M Phase 3 - Regime / Weight wiring for Multi-Alpha Combination.

Weight priority: explicit > regime routing (route_alpha_by_regime) > safe
equal default. Fail-closed: invalid explicit weights block (no silent
fallback). No expected_edge_bps; no AlphaGate / execution layer / portfolio / execution.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.layer7_evolution.alpha.combination import (
    attach_routed_combination_to_state,
    combine_alpha_signals,
)
from sigforge.layer7_evolution.alpha.combination_weights import (
    WeightResolution,
    resolve_combination_weights,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal(
    alpha_ref: str,
    *,
    composite_factor_score: float | None = 1.0,
) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol="BTC/USDT",
        horizon=12,
        expected_edge_bps=None,
        composite_factor_score=composite_factor_score,
        regime="",
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )


def _alpha_score(regime: str, regime_score: float, samples: int = 20):
    return SimpleNamespace(
        regime_samples={regime: samples},
        regime_scores={regime: regime_score},
    )


def test_explicit_priority_over_regime() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    resolution = resolve_combination_weights(
        signals=signals,
        regime="trending",
        explicit_weights={"ob_1": 2.0, "ob_2": 1.0},
        alpha_scores={
            "funding": _alpha_score("trending", 9.0),
            "orderbook": _alpha_score("trending", 1.0),
        },
        alpha_ref_family=lambda ref: {"ob_1": "orderbook", "ob_2": "funding"}[ref],
    )
    assert resolution.source == "explicit"
    assert resolution.weights == {"ob_1": 2.0, "ob_2": 1.0}


def test_explicit_invalid_negative_fail_closed() -> None:
    resolution = resolve_combination_weights(
        signals=[_signal("ob_1")],
        explicit_weights={"ob_1": -1.0},
    )
    assert resolution.source == "invalid_explicit"
    assert resolution.weights is None
    assert resolution.reasons


def test_explicit_invalid_partial_coverage_fail_closed() -> None:
    resolution = resolve_combination_weights(
        signals=[_signal("ob_1"), _signal("ob_2")],
        explicit_weights={"ob_1": 1.0},
    )
    assert resolution.source == "invalid_explicit"


def test_no_regime_safe_default() -> None:
    resolution = resolve_combination_weights(
        signals=[_signal("ob_1"), _signal("ob_2")],
        regime="",
    )
    assert resolution.source == "none"
    assert resolution.weights is None
    result = combine_alpha_signals(
        signals=[_signal("ob_1"), _signal("ob_2")],
    )
    assert result.state == "combined"
    assert result.weight_source == "equal"
    assert result.weights["ob_1"] == pytest.approx(0.5)


def test_regime_routing_weights_mapped() -> None:
    signals = [_signal("ob_1"), _signal("ob_2")]
    family_map = {"ob_1": "orderbook", "ob_2": "funding"}
    resolution = resolve_combination_weights(
        signals=signals,
        regime="trending",
        alpha_scores={
            "funding": _alpha_score("trending", 9.0),
            "orderbook": _alpha_score("trending", 1.0),
        },
        alpha_ref_family=lambda ref: family_map[ref],
    )
    assert resolution.source == "regime"
    assert resolution.weights is not None
    # funding regime score higher -> ob_2 (funding) weight > ob_1 (orderbook)
    assert resolution.weights["ob_2"] > resolution.weights["ob_1"]


def test_regime_routing_no_family_map_safe_default() -> None:
    resolution = resolve_combination_weights(
        signals=[_signal("ob_1"), _signal("ob_2")],
        regime="trending",
        alpha_scores={
            "funding": _alpha_score("trending", 9.0),
            "orderbook": _alpha_score("trending", 1.0),
        },
        alpha_ref_family=None,
    )
    assert resolution.source == "none"
    assert resolution.weights is None


def test_regime_routing_partial_coverage_safe_default() -> None:
    resolution = resolve_combination_weights(
        signals=[_signal("ob_1"), _signal("ob_2")],
        regime="trending",
        alpha_scores={"funding": _alpha_score("trending", 9.0)},
        alpha_ref_family=lambda ref: "funding" if ref == "ob_2" else None,
    )
    assert resolution.source == "none"


def test_regime_routing_error_safe_default() -> None:
    class BoomScore:
        @property
        def regime_samples(self):
            raise RuntimeError("boom")

        @property
        def regime_scores(self):
            raise RuntimeError("boom")

    resolution = resolve_combination_weights(
        signals=[_signal("ob_1")],
        regime="trending",
        alpha_scores={"funding": BoomScore()},
        alpha_ref_family=lambda ref: "funding",
    )
    assert resolution.source == "none"


def test_attach_routed_invalid_explicit_blocks() -> None:
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": [_signal("ob_1")],
    }
    out = attach_routed_combination_to_state(
        state,
        regime="trending",
        explicit_weights={"ob_1": -1.0},
    )
    assert out["alpha_combination"] is None


def test_attach_routed_regime_weights_applied() -> None:
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": [
            _signal("ob_1", composite_factor_score=1.0),
            _signal("ob_2", composite_factor_score=1.0),
        ],
    }
    family_map = {"ob_1": "orderbook", "ob_2": "funding"}
    out = attach_routed_combination_to_state(
        state,
        regime="trending",
        alpha_scores={
            "funding": _alpha_score("trending", 9.0),
            "orderbook": _alpha_score("trending", 1.0),
        },
        alpha_ref_family=lambda ref: family_map[ref],
    )
    combo = out["alpha_combination"]
    assert combo["state"] == "combined"
    assert combo["weight_source"] == "regime"
    assert combo["weights"]["ob_2"] > combo["weights"]["ob_1"]
    assert "expected_edge_bps" not in combo


def test_attach_routed_default_equal() -> None:
    state: dict = {
        "symbol": "BTC/USDT",
        "regime": "trending",
        "alpha_signals": [
            _signal("ob_1"),
            _signal("ob_2"),
        ],
    }
    out = attach_routed_combination_to_state(state, regime="trending")
    combo = out["alpha_combination"]
    assert combo["state"] == "combined"
    assert combo["weight_source"] == "equal"
    assert combo["weights"]["ob_1"] == pytest.approx(0.5)


def test_weight_source_in_to_dict() -> None:
    result = combine_alpha_signals(
        signals=[_signal("ob_1")],
        weight_source="explicit",
    )
    assert result.weight_source == "explicit"
    assert result.to_dict()["weight_source"] == "explicit"


def test_combine_with_regime_weights_source() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", composite_factor_score=1.0),
            _signal("ob_2", composite_factor_score=3.0),
        ],
        weights={"ob_1": 1.0, "ob_2": 3.0},
        weight_source="regime",
    )
    assert result.weight_source == "regime"
    assert result.combined_score == pytest.approx(0.25 * 1.0 + 0.75 * 3.0)

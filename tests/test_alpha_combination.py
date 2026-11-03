"""Wave M Phase 1 - Multi-Alpha Combination Core (pure, fail-closed).

Combines multiple resolver-eligible alpha signals into an advisory
AlphaCombination. NEVER derives or produces ``expected_edge_bps``; no
AlphaGate / execution layer / portfolio / registry / ledger / persistence.
"""

from __future__ import annotations

import math

import pytest

from sigforge.layer7_evolution.alpha.combination import (
    AlphaCombination,
    combine_alpha_signals,
)
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput


def _signal(
    alpha_ref: str,
    *,
    symbol: str = "BTC/USDT",
    horizon: int = 12,
    regime: str = "",
    composite_factor_score: float | None = 1.0,
) -> AlphaSignalInput:
    return AlphaSignalInput(
        alpha_ref=alpha_ref,
        symbol=symbol,
        horizon=horizon,
        expected_edge_bps=None,
        composite_factor_score=composite_factor_score,
        regime=regime,
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )


def test_empty_signals_no_alpha() -> None:
    result = combine_alpha_signals(signals=[])
    assert result.state == "no_alpha"
    assert result.selected_alpha_refs == ()
    assert result.combined_score is None


def test_single_signal_combined() -> None:
    result = combine_alpha_signals(signals=[_signal("ob_1", composite_factor_score=2.0)])
    assert result.state == "combined"
    assert result.selected_alpha_refs == ("ob_1",)
    assert result.weights == {"ob_1": 1.0}
    assert result.combined_score == pytest.approx(2.0)


def test_multi_equal_weights_normalized() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=1.0),
        _signal("ob_2", composite_factor_score=3.0),
        _signal("ob_3", composite_factor_score=2.0),
    ]
    result = combine_alpha_signals(signals=signals, regime="trending")
    assert result.state == "combined"
    assert set(result.selected_alpha_refs) == {"ob_1", "ob_2", "ob_3"}
    assert result.weights["ob_1"] == pytest.approx(1 / 3)
    assert result.combined_score == pytest.approx(2.0)  # mean of 1,3,2
    assert result.regime == "trending"


def test_explicit_weights_normalized() -> None:
    signals = [
        _signal("ob_1", composite_factor_score=1.0),
        _signal("ob_2", composite_factor_score=3.0),
    ]
    result = combine_alpha_signals(
        signals=signals,
        weights={"ob_1": 1.0, "ob_2": 3.0},
    )
    assert result.weights["ob_1"] == pytest.approx(0.25)
    assert result.weights["ob_2"] == pytest.approx(0.75)
    assert result.combined_score == pytest.approx(0.25 * 1.0 + 0.75 * 3.0)


def test_duplicate_alpha_ref_blocked() -> None:
    signals = [_signal("ob_1"), _signal("ob_1")]
    result = combine_alpha_signals(signals=signals)
    assert result.state == "blocked"
    assert any("duplicate" in r for r in result.reasons)


@pytest.mark.parametrize(
    "bad_weights",
    [
        {"ob_1": -1.0},
        {"ob_1": 0.0},
        {"ob_1": math.inf},
        {"ob_1": math.nan},
        {"ob_unknown": 1.0},
    ],
)
def test_invalid_weights_blocked(bad_weights: dict) -> None:
    result = combine_alpha_signals(
        signals=[_signal("ob_1")],
        weights=bad_weights,
    )
    assert result.state == "blocked"


def test_weights_must_cover_all_signals() -> None:
    result = combine_alpha_signals(
        signals=[_signal("ob_1"), _signal("ob_2")],
        weights={"ob_1": 1.0},
    )
    assert result.state == "blocked"
    assert any("cover" in r for r in result.reasons)


def test_symbol_mismatch_blocked() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", symbol="BTC/USDT"),
            _signal("ob_2", symbol="ETH/USDT"),
        ]
    )
    assert result.state == "blocked"
    assert any("symbol" in r for r in result.reasons)


def test_regime_mismatch_blocked() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", regime="trending"),
            _signal("ob_2", regime="ranging"),
        ],
        regime="trending",
    )
    assert result.state == "blocked"
    assert any("regime" in r for r in result.reasons)


def test_horizon_mismatch_blocked() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", horizon=12),
            _signal("ob_2", horizon=6),
        ]
    )
    assert result.state == "blocked"
    assert any("horizon" in r for r in result.reasons)


def test_no_expected_edge_bps_in_output() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", composite_factor_score=0.9),
            _signal("ob_2", composite_factor_score=0.2),
        ],
        regime="trending",
    )
    payload = result.to_dict()
    assert "expected_edge_bps" not in payload
    assert "edge_bps" not in payload
    assert result.combined_score is not None  # advisory score, NOT an edge


def test_no_scorable_signals_score_none() -> None:
    result = combine_alpha_signals(
        signals=[
            _signal("ob_1", composite_factor_score=None),
            _signal("ob_2", composite_factor_score=None),
        ]
    )
    assert result.state == "combined"
    assert result.combined_score is None
    assert any("scorable" in r for r in result.reasons)


def test_dict_form_signals_supported() -> None:
    signals = [
        {
            "alpha_ref": "ob_1",
            "symbol": "BTC/USDT",
            "horizon": 12,
            "regime": "",
            "composite_factor_score": 2.0,
            "expected_edge_bps": None,
        },
        {
            "alpha_ref": "ob_2",
            "symbol": "BTC/USDT",
            "horizon": 12,
            "regime": "",
            "composite_factor_score": 4.0,
            "expected_edge_bps": None,
        },
    ]
    result = combine_alpha_signals(signals=signals)
    assert result.state == "combined"
    assert result.combined_score == pytest.approx(3.0)


def test_to_dict_serializable() -> None:
    result = combine_alpha_signals(
        signals=[_signal("ob_1", composite_factor_score=2.0)],
        regime="trending",
    )
    payload = result.to_dict()
    assert payload["state"] == "combined"
    assert payload["selected_alpha_refs"] == ["ob_1"]
    assert payload["weights"] == {"ob_1": 1.0}
    assert payload["combined_score"] == 2.0
    assert payload["regime"] == "trending"

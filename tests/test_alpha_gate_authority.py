"""Wave K Phase 2 - AlphaGate consumer of AlphaAuthorityDecision.

Covers the optional ``alpha_authority`` seam on ``run_alpha_gate``: default
forecast-edge path unchanged; only ENHANCE_ACTIVE with a valid edge feeds the
gate; every other state / condition falls back to the existing semantics.
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
    authority_edge_bps,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.gate import AlphaGate


def _forecast(direction_prob: float = 0.6, confidence: float = 0.55):
    return SimpleNamespace(
        direction_prob=direction_prob,
        confidence=confidence,
        forecast_return=None,
        quantiles={},
        trend="up",
    )


def _gate(min_edge_bps: float = 8.0) -> AlphaGate:
    return AlphaGate(AlphaSettings(enabled=True, min_edge_bps=min_edge_bps))


def _app(alpha_gate: AlphaGate) -> SimpleNamespace:
    return SimpleNamespace(alpha_gate=alpha_gate, settings=None)


def _decision(
    state: AlphaAuthorityState,
    *,
    allowed: bool = False,
    edge_bps: float | None = None,
) -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=state,
        allowed=allowed,
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        mode="enhance",
        edge_bps=edge_bps,
    )


def test_default_no_authority_uses_forecast_edge() -> None:
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.6),
        {"regime": "trending"},
    )
    # (0.6 - 0.5) * 200 - 5 = 15 bps >= min_edge_bps 8
    assert result.allowed is True
    assert result.expected_edge_bps == pytest.approx(15.0)


def test_authority_none_identical_to_default() -> None:
    app = _app(_gate())
    state = {"regime": "trending"}
    baseline = run_alpha_gate(app, "BTC/USDT", _forecast(0.6), state)
    with_authority = run_alpha_gate(
        app,
        "BTC/USDT",
        _forecast(0.6),
        state,
        alpha_authority=None,
    )
    assert baseline.allowed == with_authority.allowed
    assert baseline.reason == with_authority.reason
    assert baseline.expected_edge_bps == with_authority.expected_edge_bps


def test_enhance_active_consumes_authority_edge() -> None:
    """Forecast edge would block (0.51 -> -3 bps); authority edge 12.5 passes."""
    authority = _decision(
        AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        edge_bps=12.5,
    )
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.51),
        {"regime": "trending"},
        alpha_authority=authority,
    )
    assert result.allowed is True
    assert result.expected_edge_bps == 12.5


def test_authority_blocked_falls_back_to_forecast() -> None:
    authority = _decision(
        AlphaAuthorityState.BLOCKED,
        allowed=False,
        edge_bps=None,
    )
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.51),
        {"regime": "trending"},
        alpha_authority=authority,
    )
    assert result.allowed is False
    # forecast fallback: max(edge(0.51), edge(0.55)) = max(-3, 5) = 5 < 8
    assert result.expected_edge_bps == pytest.approx(5.0)
    assert "min_edge_bps" in result.reason


def test_enhance_active_with_edge_none_falls_back_to_forecast() -> None:
    """Defense in depth: an ENHANCE_ACTIVE verdict with a None edge never leaks."""
    authority = _decision(
        AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        edge_bps=None,
    )
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.51),
        {"regime": "trending"},
        alpha_authority=authority,
    )
    assert result.allowed is False
    assert result.expected_edge_bps == pytest.approx(5.0)


@pytest.mark.parametrize(
    "state",
    [
        AlphaAuthorityState.NO_ALPHA,
        AlphaAuthorityState.SHADOW,
        AlphaAuthorityState.ELIGIBLE,
        AlphaAuthorityState.ENHANCE_PENDING_APPROVAL,
        AlphaAuthorityState.BLOCKED,
    ],
)
def test_non_active_states_fall_back_to_forecast(state: AlphaAuthorityState) -> None:
    authority = _decision(state, allowed=False, edge_bps=None)
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.6),
        {"regime": "trending"},
        alpha_authority=authority,
    )
    assert result.expected_edge_bps == pytest.approx(15.0)
    assert result.allowed is True


def test_production_path_gate_consumer_via_evaluate() -> None:
    """Real evaluate_alpha_authority output drives the real gate consumer."""
    approved = evaluate_alpha_authority(
        integration_mode="enhance",
        eligible_signals=[object()],
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        expected_edge_bps=12.5,
        min_edge_bps=8.0,
        registry_state="live",
        health_ok=True,
        decay_ok=True,
        evidence_ok=True,
        symbol_ok=True,
        regime_ok=True,
        sample_count=60,
        human_approved=True,
    )
    assert approved.state is AlphaAuthorityState.ENHANCE_ACTIVE
    result = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.51),
        {"regime": "trending"},
        alpha_authority=approved,
    )
    assert result.allowed is True
    assert result.expected_edge_bps == 12.5

    blocked = evaluate_alpha_authority(
        integration_mode="enhance",
        eligible_signals=[object()],
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        expected_edge_bps=None,
        min_edge_bps=8.0,
        registry_state="live",
        health_ok=True,
        decay_ok=True,
        evidence_ok=True,
        symbol_ok=True,
        regime_ok=True,
        sample_count=60,
    )
    assert blocked.state is AlphaAuthorityState.BLOCKED
    result_blocked = run_alpha_gate(
        _app(_gate()),
        "BTC/USDT",
        _forecast(direction_prob=0.51),
        {"regime": "trending"},
        alpha_authority=blocked,
    )
    assert result_blocked.allowed is False
    assert result_blocked.expected_edge_bps == pytest.approx(5.0)


def test_authority_edge_bps_helper_returns_valid_edge_only() -> None:
    active = _decision(
        AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        edge_bps=12.5,
    )
    assert authority_edge_bps(active) == 12.5
    assert authority_edge_bps(None) is None
    for state in (
        AlphaAuthorityState.NO_ALPHA,
        AlphaAuthorityState.SHADOW,
        AlphaAuthorityState.ELIGIBLE,
        AlphaAuthorityState.ENHANCE_PENDING_APPROVAL,
        AlphaAuthorityState.BLOCKED,
    ):
        assert authority_edge_bps(_decision(state, allowed=False, edge_bps=12.5)) is None
    assert (
        authority_edge_bps(
            _decision(AlphaAuthorityState.ENHANCE_ACTIVE, allowed=False, edge_bps=12.5)
        )
        is None
    )


@pytest.mark.parametrize(
    "bad_edge",
    [None, 0.0, -1.0, math.inf, math.nan],
)
def test_authority_edge_bps_helper_fail_closed(bad_edge: float | None) -> None:
    decision = _decision(
        AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        edge_bps=bad_edge,
    )
    assert authority_edge_bps(decision) is None

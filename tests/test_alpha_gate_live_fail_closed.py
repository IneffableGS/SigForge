from __future__ import annotations

from types import SimpleNamespace

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)


def _forecast():
    return SimpleNamespace(
        direction_prob=0.9,
        confidence=0.9,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )


def _app():
    return SimpleNamespace(mode="live", alpha_gate=None, settings=None)


def _active_authority() -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="alpha_1",
        mode="enhance",
        edge_bps=25.0,
    )


def test_live_missing_gate_without_authority_denies():
    result = run_alpha_gate(
        _app(),
        "SOL/USDT",
        _forecast(),
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False
    assert result.reason == "live alpha gate missing (fail-closed)"


def test_live_missing_gate_with_active_authority_denies():
    result = run_alpha_gate(
        _app(),
        "SOL/USDT",
        _forecast(),
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
        alpha_authority=_active_authority(),
    )
    assert result.allowed is False
    assert result.reason == "live alpha gate missing (fail-closed)"

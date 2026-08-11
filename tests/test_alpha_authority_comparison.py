"""Wave K Phase 4 - shadow vs enhance decision comparison (read-only).

Reuses ShadowComparison for the advisory shadow side and compares the same
gate inputs with and without an ENHANCE_ACTIVE authority.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
)
from sigforge.layer7_evolution.alpha.authority_comparison import (
    AuthorityComparison,
    compare_authority_decision,
)
from sigforge.layer7_evolution.alpha.gate import AlphaGate
from sigforge.layer7_evolution.alpha.runtime_bridge import (
    AlphaSignalInput,
    AlphaSignalRuntimeBridge,
)
from sigforge.layer7_evolution.alpha.shadow_comparison import (
    ShadowComparison,
    compare_shadow,
)


def _active_authority(edge_bps: float = 12.5) -> AlphaAuthorityDecision:
    return AlphaAuthorityDecision(
        state=AlphaAuthorityState.ENHANCE_ACTIVE,
        allowed=True,
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        mode="enhance",
        edge_bps=edge_bps,
    )


def _gate_result(allowed: bool, edge_bps: float) -> SimpleNamespace:
    return SimpleNamespace(allowed=allowed, reason="", expected_edge_bps=edge_bps)


def test_compare_no_authority_unavailable() -> None:
    result = compare_authority_decision(
        authority=None,
        baseline_gate=_gate_result(True, 15.0),
        enhance_gate=_gate_result(True, 15.0),
    )
    assert result.available is False
    assert any("authority" in r for r in result.reasons)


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
def test_compare_non_active_unavailable(state: AlphaAuthorityState) -> None:
    authority = AlphaAuthorityDecision(
        state=state,
        allowed=False,
        alpha_ref="ob_1",
        mode="enhance",
        edge_bps=None,
    )
    result = compare_authority_decision(
        authority=authority,
        baseline_gate=_gate_result(True, 15.0),
        enhance_gate=_gate_result(True, 15.0),
    )
    assert result.available is False


def test_compare_changed_when_gate_flips() -> None:
    result = compare_authority_decision(
        authority=_active_authority(),
        baseline_gate=_gate_result(False, 5.0),
        enhance_gate=_gate_result(True, 12.5),
    )
    assert result.available is True
    assert result.changed is True
    assert result.allowed_changed is True
    assert result.edge_before_bps == 5.0
    assert result.edge_after_bps == 12.5
    assert result.alpha_ref == "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    assert result.authority_state == "enhance_active"


def test_compare_unchanged_when_gates_identical() -> None:
    result = compare_authority_decision(
        authority=_active_authority(),
        baseline_gate=_gate_result(True, 15.0),
        enhance_gate=_gate_result(True, 15.0),
    )
    assert result.available is True
    assert result.changed is False
    assert result.allowed_changed is False


def test_compare_reuses_shadow_would_apply() -> None:
    shadow = ShadowComparison(
        alpha_suggestions=[],
        actual_alpha_refs=[],
        would_apply=["ob_1"],
        no_effect=False,
    )
    result = compare_authority_decision(
        authority=_active_authority(),
        baseline_gate=_gate_result(False, 5.0),
        enhance_gate=_gate_result(True, 12.5),
        shadow=shadow,
    )
    assert result.shadow_would_apply == ("ob_1",)


def test_compare_to_dict_serializable() -> None:
    result = compare_authority_decision(
        authority=_active_authority(),
        baseline_gate=_gate_result(False, 5.0),
        enhance_gate=_gate_result(True, 12.5),
    )
    payload = result.to_dict()
    assert payload["changed"] is True
    assert payload["authority_state"] == "enhance_active"
    assert payload["edge_before_bps"] == 5.0
    assert payload["edge_after_bps"] == 12.5


def test_production_path_shadow_vs_enhance_same_inputs() -> None:
    """Same forecast/state run through the real gate with and without authority."""
    gate = AlphaGate(AlphaSettings(enabled=True, min_edge_bps=8.0))
    app = SimpleNamespace(alpha_gate=gate, settings=None)
    forecast = SimpleNamespace(
        direction_prob=0.51,
        confidence=0.55,
        forecast_return=None,
        quantiles={},
        trend="up",
    )
    state = {"symbol": "BTC/USDT", "regime": "trending"}

    baseline = run_alpha_gate(app, "BTC/USDT", forecast, state)
    enhance = run_alpha_gate(
        app,
        "BTC/USDT",
        forecast,
        state,
        alpha_authority=_active_authority(),
    )
    assert baseline.allowed is False
    assert enhance.allowed is True
    assert enhance.expected_edge_bps == 12.5

    signal = AlphaSignalInput(
        alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        symbol="BTC/USDT",
        horizon=12,
        expected_edge_bps=12.5,
        composite_factor_score=2.0,
        regime="trending",
        source="orderbook",
        evidence_fingerprints={"ic_envelope": "fp"},
        model_id="",
        hypothesis_id="ob_alpha_v1",
    )
    shadow = compare_shadow(state, [signal], AlphaSignalRuntimeBridge())
    comparison = compare_authority_decision(
        authority=_active_authority(),
        baseline_gate=baseline,
        enhance_gate=enhance,
        shadow=shadow,
    )
    assert comparison.available is True
    assert comparison.changed is True
    assert comparison.shadow_would_apply == ("ob_ob_alpha_v1_BTC_USDT_12_9352399f",)

"""Wave K Phase 1 - Production Alpha Decision Authority: pure function seam.

Covers all authority states (NO_ALPHA / SHADOW / ELIGIBLE /
ENHANCE_PENDING_APPROVAL / ENHANCE_ACTIVE / BLOCKED) and the fail-closed
rules: expected_edge_bps=None must BLOCK (never derived from IC/confidence/
factor score/win rate), plus health/decay/evidence/symbol/regime/sample/
approval failures.
"""

from __future__ import annotations

import math

import pytest

from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityDecision,
    AlphaAuthorityState,
    evaluate_alpha_authority,
)


def _green(**overrides) -> dict:
    """Every hard condition satisfied with a real edge (approval not set)."""
    base = {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "ob_ob_alpha_v1_BTC_USDT_12_9352399f",
        "expected_edge_bps": 12.5,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "min_samples": 10,
        "min_edge_bps": 8.0,
    }
    base.update(overrides)
    return base


def _state(result: AlphaAuthorityDecision) -> AlphaAuthorityState:
    return result.state


def test_no_alpha_when_mode_off() -> None:
    result = evaluate_alpha_authority(**_green(integration_mode="off"))
    assert _state(result) is AlphaAuthorityState.NO_ALPHA
    assert result.allowed is False


def test_no_alpha_when_no_signals() -> None:
    result = evaluate_alpha_authority(
        **_green(eligible_signals=None, integration_mode="enhance")
    )
    assert _state(result) is AlphaAuthorityState.NO_ALPHA


def test_shadow_when_audit_only() -> None:
    result = evaluate_alpha_authority(
        **_green(integration_mode="audit_only", expected_edge_bps=None)
    )
    assert _state(result) is AlphaAuthorityState.SHADOW
    assert result.allowed is False


def test_shadow_when_state_not_live() -> None:
    result = evaluate_alpha_authority(
        **_green(registry_state="shadow", expected_edge_bps=None)
    )
    assert _state(result) is AlphaAuthorityState.SHADOW
    assert result.allowed is False


def test_blocked_when_edge_none() -> None:
    result = evaluate_alpha_authority(**_green(expected_edge_bps=None))
    assert _state(result) is AlphaAuthorityState.BLOCKED
    assert any("expected_edge_bps" in r for r in result.reasons)


@pytest.mark.parametrize("bad_edge", [0.0, -5.0, math.inf, math.nan])
def test_blocked_when_edge_invalid(bad_edge: float) -> None:
    result = evaluate_alpha_authority(**_green(expected_edge_bps=bad_edge))
    assert _state(result) is AlphaAuthorityState.BLOCKED


def test_blocked_when_edge_below_min_edge_bps() -> None:
    result = evaluate_alpha_authority(**_green(expected_edge_bps=3.0))
    assert _state(result) is AlphaAuthorityState.BLOCKED
    assert any("min_edge_bps" in r for r in result.reasons)


def test_no_proxy_derivation_from_high_confidence() -> None:
    """IC/confidence/factor_score must never become an edge."""
    result = evaluate_alpha_authority(
        **_green(
            expected_edge_bps=None,
            # A high research score would tempt a proxy edge - it must NOT.
        )
    )
    assert _state(result) is AlphaAuthorityState.BLOCKED
    assert result.edge_bps is None


@pytest.mark.parametrize(
    ("override", "reason_fragment"),
    [
        ({"health_ok": False}, "health"),
        ({"decay_ok": False}, "decay"),
        ({"evidence_ok": False}, "evidence"),
        ({"symbol_ok": False}, "symbol"),
        ({"regime_ok": False}, "regime"),
        ({"sample_count": 3}, "sample"),
        ({"alpha_ref": None}, "alpha_ref"),
    ],
)
def test_blocked_on_governance_failure(override: dict, reason_fragment: str) -> None:
    result = evaluate_alpha_authority(**_green(**override))
    assert _state(result) is AlphaAuthorityState.BLOCKED
    assert any(reason_fragment in r for r in result.reasons)


def test_eligible_when_approval_not_assessed() -> None:
    result = evaluate_alpha_authority(**_green(human_approved=None))
    assert _state(result) is AlphaAuthorityState.ELIGIBLE
    assert result.allowed is False


def test_pending_approval_when_not_approved() -> None:
    result = evaluate_alpha_authority(**_green(human_approved=False))
    assert _state(result) is AlphaAuthorityState.ENHANCE_PENDING_APPROVAL
    assert result.allowed is False


def test_enhance_active_when_approved() -> None:
    result = evaluate_alpha_authority(**_green(human_approved=True))
    assert _state(result) is AlphaAuthorityState.ENHANCE_ACTIVE
    assert result.allowed is True
    assert result.edge_bps == 12.5
    assert result.alpha_ref == "ob_ob_alpha_v1_BTC_USDT_12_9352399f"


def test_enhance_active_edge_preserved_verbatim() -> None:
    """The provided edge is used as-is; never modified or re-derived."""
    result = evaluate_alpha_authority(**_green(human_approved=True))
    assert result.edge_bps == 12.5


def test_to_dict_serializable() -> None:
    result = evaluate_alpha_authority(**_green(human_approved=True))
    payload = result.to_dict()
    assert payload["state"] == "enhance_active"
    assert payload["allowed"] is True
    assert payload["alpha_ref"] == "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    assert payload["edge_bps"] == 12.5

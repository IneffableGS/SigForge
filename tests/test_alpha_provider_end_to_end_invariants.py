from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.decision_pipeline import run_alpha_gate
from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityState,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _authority_green(edge_bps: float | None) -> dict:
    return {
        "integration_mode": "enhance",
        "eligible_signals": [object()],
        "alpha_ref": "alpha_1",
        "expected_edge_bps": edge_bps,
        "registry_state": "live",
        "health_ok": True,
        "decay_ok": True,
        "evidence_ok": True,
        "symbol_ok": True,
        "regime_ok": True,
        "sample_count": 60,
        "human_approved": True,
    }


def _record(return_pct: float) -> dict:
    return {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 60,
        "window_returns": [return_pct] * 60,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": iso_before(days=5),
        "horizon": "6",
        "_evidence_trace_id": "trace-1",
    }


def test_no_certified_evidence_blocks_authority():
    result = evaluate_alpha_authority(**_authority_green(None))
    assert result.state is AlphaAuthorityState.BLOCKED


def test_ci_low_below_22_blocks_evidence():
    evidence = validate_alpha_evidence(_record(0.0038), hypothesis_id="h1", expected_horizon="6")
    assert evidence is not None
    assert evidence.certified is False


def test_ci_low_at_22_certifies_but_authority_requires_full_conditions():
    evidence = validate_alpha_evidence(_record(0.0039), hypothesis_id="h1", expected_horizon="6")
    assert evidence is not None
    assert evidence.certified is True
    result = evaluate_alpha_authority(**_authority_green(evidence.edge_bps))
    assert result.state is AlphaAuthorityState.ENHANCE_ACTIVE


def test_legacy_8_bps_cannot_bypass_authority():
    result = evaluate_alpha_authority(**_authority_green(12.0))
    assert result.state is AlphaAuthorityState.BLOCKED


def test_live_missing_alpha_gate_denies():
    app = SimpleNamespace(mode="live", alpha_gate=None, settings=None)
    forecast = SimpleNamespace(
        direction_prob=0.9,
        confidence=0.9,
        forecast_return=0.01,
        quantiles={},
        trend="up",
    )
    result = run_alpha_gate(
        app,
        "SOL/USDT",
        forecast,
        {"regime": "ranging", "decision": SimpleNamespace(action="open_long")},
    )
    assert result.allowed is False

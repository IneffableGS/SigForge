from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.authority import (
    AlphaAuthorityState,
    evaluate_alpha_authority,
)
from sigforge.layer7_evolution.alpha.measured_edge import resolve_measured_edge
from sigforge.layer7_evolution.alpha.readiness_authority import (
    evaluate_authority_readiness,
)
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _authority_green(edge_bps: float) -> dict:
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


def _readiness_green(edge_bps: float) -> dict:
    return {
        "state_machine_complete": True,
        "resolver_gating_ok": True,
        "gate_consumer_ok": True,
        "audit_binding_ok": True,
        "comparison_ok": True,
        "fail_closed_ok": True,
        "default_path_zero_change": True,
        "frozen_zone_zero_diff": True,
        "canonical_hygiene_ok": True,
        "expected_edge_bps": edge_bps,
        "edge_provenance": "real_validated",
        "human_approved": True,
        "integration_mode": "enhance",
    }


def _record(return_pct: float) -> dict:
    return {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 20,
        "window_returns": [return_pct] * 20,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": iso_before(days=5),
    }


def test_authority_default_is_canonical():
    assert evaluate_alpha_authority(**_authority_green(21.99)).state is AlphaAuthorityState.BLOCKED
    assert evaluate_alpha_authority(**_authority_green(22.0)).state is AlphaAuthorityState.ENHANCE_ACTIVE


def test_readiness_default_is_canonical():
    assert evaluate_authority_readiness(**_readiness_green(21.99)).evidence_ready is False
    assert evaluate_authority_readiness(**_readiness_green(22.0)).production_enablement_ready is True


def test_measured_edge_default_is_canonical():
    assert resolve_measured_edge(_record(0.002199), hypothesis_id="h1") is None
    edge = resolve_measured_edge(_record(0.0022), hypothesis_id="h1")
    assert edge is not None
    assert edge.edge_bps == 22.0

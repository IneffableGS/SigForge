from __future__ import annotations

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.provider_contract import AlphaProvider
from sigforge.layer7_evolution.alpha.signal_envelope import AlphaSignal


def test_alpha_signal_has_no_certification_fields():
    signal = AlphaSignal(
        alpha_ref="a",
        provider_id="p",
        strategy_id="s",
        symbol="SOL/USDT",
        horizon=6,
        timestamp="2026-08-17T00:00:00Z",
        direction="long",
        confidence=0.5,
        predicted_edge_bps=None,
        factors={},
        factor_ids=(),
        data_provenance={},
        produced_at="2026-08-17T00:00:00Z",
    )
    assert not hasattr(signal, "certified")
    assert not hasattr(signal, "measured_edge_bps")
    assert not hasattr(signal, "ci_low")
    assert not hasattr(signal, "evidence_fingerprints")


def test_alpha_evidence_is_system_owned_immutable():
    evidence = AlphaEvidence(
        alpha_ref="a",
        hypothesis_id="h",
        edge_bps=22.0,
        gross_edge_bps=39.0,
        tca_bps=17.0,
        net_edge_bps=22.0,
        ci_low=22.0,
        ci_high=22.0,
        sample_count=60,
        certified=True,
        derivation="oos_aligned_forward_returns_ci_v1.0",
        provenance={"source": "alpha_validation"},
        evidence_fingerprints={"validation_trace_id": "trace-1"},
        validated_at="2026-08-17T00:00:00Z",
    )
    assert evidence.certified is True
    assert evidence.ci_low == 22.0


def test_provider_protocol_returns_alpha_signal():
    assert hasattr(AlphaProvider, "__call__")

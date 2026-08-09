"""Sprint 8 Commit 1: EvidenceEnvelope + deterministic fingerprint + binding validator."""

from __future__ import annotations

import pytest

from sigforge.contracts.evidence_envelope import (
    EvidenceEnvelope,
    make_envelope,
    parse_envelope,
)
from sigforge.layer7_evolution.promotion.evidence import EvidenceBindingValidator


def _envelope(**overrides) -> EvidenceEnvelope:
    fields = dict(
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="backtest_disclosure",
        stage="backtest",
        scope="model",
        data={"slippage_model": "bps2"},
    )
    fields.update(overrides)
    return make_envelope(**fields)


def test_fingerprint_is_deterministic() -> None:
    a = _envelope()
    b = _envelope()
    assert a.envelope_fingerprint == b.envelope_fingerprint
    assert len(a.envelope_fingerprint) == 64


def test_fingerprint_excludes_produced_at() -> None:
    a = _envelope(produced_at="2026-01-01T00:00:00+00:00")
    b = _envelope(produced_at="2026-08-09T12:00:00+00:00")
    assert a.envelope_fingerprint == b.envelope_fingerprint


def test_fingerprint_sensitive_to_binding_fields() -> None:
    base = _envelope()
    for field, value in (
        ("model_id", "other"),
        ("manifest_fingerprint", "other_fp"),
        ("evidence_name", "oos_ic"),
        ("stage", "paper"),
        ("scope", "system"),
        ("research_only", True),
    ):
        changed = _envelope(**{field: value})
        assert changed.envelope_fingerprint != base.envelope_fingerprint, field


def test_model_scope_requires_model_id_and_fingerprint() -> None:
    with pytest.raises(ValueError):
        _envelope(model_id="")
    with pytest.raises(ValueError):
        _envelope(manifest_fingerprint="")


def test_invalid_scope_rejected() -> None:
    with pytest.raises(ValueError):
        _envelope(scope="hybrid")


def test_parse_round_trip_preserves_fields_and_fingerprint() -> None:
    env = _envelope(produced_at="2026-08-09T00:00:00+00:00")
    import json

    parsed = parse_envelope(json.dumps(env.to_dict()))
    assert parsed.envelope_fingerprint == env.envelope_fingerprint
    assert parsed.model_id == "m1"
    assert parsed.data["slippage_model"] == "bps2"
    assert parsed.verify_fingerprint() is True


def test_parse_rejects_tampered_data() -> None:
    env = _envelope()
    import json

    payload = env.to_dict()
    payload["data"]["slippage_model"] = "tampered"
    with pytest.raises(ValueError):
        parse_envelope(json.dumps(payload))


def test_parse_rejects_missing_field() -> None:
    env = _envelope()
    import json

    payload = env.to_dict()
    del payload["stage"]
    with pytest.raises(ValueError):
        parse_envelope(json.dumps(payload))


def test_parse_rejects_non_object() -> None:
    with pytest.raises(ValueError):
        parse_envelope("[1,2,3]")


def test_validator_accepts_matching_envelope() -> None:
    env = _envelope()
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="backtest_disclosure",
        target_stage="backtest",
    )
    assert reasons == []


def test_validator_rejects_model_id_mismatch() -> None:
    env = _envelope()
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="other",
        manifest_fingerprint="fp_manifest",
        evidence_name="backtest_disclosure",
        target_stage="backtest",
    )
    assert any("model_id mismatch" in r for r in reasons)


def test_validator_rejects_manifest_mismatch() -> None:
    env = _envelope()
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="other_fp",
        evidence_name="backtest_disclosure",
        target_stage="backtest",
    )
    assert any("manifest_fingerprint mismatch" in r for r in reasons)


def test_validator_rejects_evidence_name_mismatch() -> None:
    env = _envelope()
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="oos_ic",
        target_stage="backtest",
    )
    assert any("evidence_name mismatch" in r for r in reasons)


def test_validator_rejects_stage_mismatch() -> None:
    env = _envelope(stage="paper")
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="backtest_disclosure",
        target_stage="backtest",
    )
    assert any("stage mismatch" in r for r in reasons)


def test_validator_blocks_research_only_for_small_live() -> None:
    env = _envelope(
        evidence_name="oos_ic",
        stage="small_live",
        research_only=True,
    )
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="oos_ic",
        target_stage="small_live",
    )
    assert any("research_only" in r for r in reasons)


def test_validator_accepts_research_only_for_research_stage() -> None:
    env = _envelope(
        evidence_name="oos_ic",
        stage="research",
        research_only=True,
    )
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="oos_ic",
        target_stage="research",
    )
    assert reasons == []


def test_validator_system_scope_does_not_require_model_binding() -> None:
    env = _envelope(
        model_id="",
        manifest_fingerprint="",
        evidence_name="tca",
        stage="demo",
        scope="system",
    )
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="tca",
        target_stage="demo",
    )
    assert reasons == []


def test_validator_requires_declared_scope_for_evidence_name() -> None:
    env = _envelope(evidence_name="backtest_disclosure", scope="system", stage="backtest")
    reasons = EvidenceBindingValidator().validate(
        env,
        model_id="m1",
        manifest_fingerprint="fp_manifest",
        evidence_name="backtest_disclosure",
        target_stage="backtest",
    )
    assert any("scope" in r for r in reasons)

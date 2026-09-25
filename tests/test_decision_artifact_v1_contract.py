"""Contract-surface tests for DecisionArtifact-v1 (RCS-15B / D-JEV-09-P1).

Scope: the P1 contract surface ONLY.  No Jev API, no network, no research run, no
ResearchEvidence, no qualification, no candidate/certification/production path.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from sigforge.contracts import decision_artifact_v1 as da
from sigforge.contracts.canonical_serialization import CanonicalizationError, is_hex64

REPO = Path(__file__).resolve().parents[1]
EVIDENCE = REPO / "docs/research/rcs-15b/recovery-immutable-evidence"
FIXTURE = REPO / "docs/research/rcs-15/validation-fixture.json"
SCHEMA_DOC = REPO / "docs/research/rcs-15b/decisionartifact-v1-schema.json"

HEX = "a" * 64


def _envelope(**overrides):
    fields = {
        "decision_id": "rcs15b-p1-contract-vector-1",
        "created_at_utc": "2026-09-25T07:44:32Z",
        "forecast_fingerprint": "e928e215aa50eec0f55c8926e00528defd96abf6253a2bee8ed309318cfa7068",
        "state_fingerprint": "bbcb13d1ea874ecf2ddac7a31c35aebe7b66f26e463f5fff68beeae03d7293c2",
        "question_schema_fingerprint": "6aad741776731fadcee58f0a7f928666a2212aaf608e802799b8322ecb5d05e1",
        "question_schema_version": "jev-validation-q-v1",
        "as_of": "2026-08-20T22:00:00Z",
        "data_availability_timestamp": "2026-08-21T00:00:00Z",
        "provider": "opencode_zen",
        "provider_endpoint": "https://opencode.ai/zen/v1/systemone",
        "requested_model": "jev-1.13",
        "resolved_model": "jev-1.13",
        "request_fingerprint": "73b36f4e950c9f93b80ba7ffbd124827917e1eb24aa6c206e0bbf0b54ef93a3b",
        "response_fingerprint": "f267fdef960fe34323d3e6112b125b3348d0af69b378aca060df79086cdb38e0",
    }
    fields.update(overrides)
    fields.setdefault(
        "response_ref",
        "docs/research/rcs-15b/recovery-immutable-evidence/"
        + da.observation_relative_path(
            fields["request_fingerprint"], fields["response_fingerprint"]
        ),
    )
    return da.DecisionArtifactV1(**fields)


# ---------------------------------------------------------------- schema surface


def test_envelope_builds_and_declares_its_identity():
    art = _envelope()
    assert art.kind == da.DECISION_ARTIFACT_KIND
    assert art.schema_version == da.DECISION_ARTIFACT_SCHEMA_VERSION
    assert art.fingerprint_rule_schema_version == da.FINGERPRINT_RULE_SCHEMA_VERSION
    assert da.FINGERPRINT_RULE_SCHEMA_VERSION == "jev-fingerprint-rule-v1"
    assert is_hex64(art.decision_fingerprint)


def test_required_fields_fail_closed():
    for field in (
        "decision_id",
        "created_at_utc",
        "forecast_fingerprint",
        "state_fingerprint",
        "question_schema_fingerprint",
        "question_schema_version",
        "as_of",
        "data_availability_timestamp",
        "provider",
        "provider_endpoint",
        "requested_model",
        "resolved_model",
        "request_fingerprint",
        "response_fingerprint",
        "response_ref",
    ):
        with pytest.raises(ValidationError):
            _envelope(**{field: None})


def test_schema_and_rule_version_are_bound():
    with pytest.raises(ValidationError, match="SCHEMA_VERSION_MISMATCH"):
        _envelope(schema_version="decision-artifact-v2")
    with pytest.raises(ValidationError, match="KIND_MISMATCH"):
        _envelope(kind="research_evidence")
    with pytest.raises(ValidationError, match="RULE_SCHEMA_VERSION_MISMATCH"):
        _envelope(fingerprint_rule_schema_version="jev-fingerprint-rule-v2")


def test_fingerprint_rule_declarations_fail_closed():
    wrong = {
        "request_fingerprint_definition": "A: sha256(json.dumps(request))",
        "request_canonicalizer_id": "sigforge.contracts.canonical_serialization.fingerprint",
        "response_fingerprint_definition": "B: sha256(canonical(parsed response))",
        "response_canonicalizer_id": "json-canonical",
        "decision_fingerprint_definition": "sha256(decision_fingerprint)",
        "decision_canonicalizer_id": "implicit",
    }
    for field, value in wrong.items():
        with pytest.raises(ValidationError, match="FINGERPRINT_RULE_DECLARATION_MISMATCH"):
            _envelope(**{field: value})


def test_hex64_enforcement_and_unknown_fields():
    with pytest.raises(ValidationError, match="HEX64"):
        _envelope(state_fingerprint="not-a-fingerprint")
    with pytest.raises(ValidationError, match="HEX64"):
        _envelope(response_fingerprint="F267FDEF")  # uppercase / short
    with pytest.raises(ValidationError):
        _envelope(unexpected_field="x")


def test_forbidden_trading_semantics_fail_closed():
    for name in ("position", "side_for_execution", "trade_intent", "leverage"):
        with pytest.raises(ValidationError, match="DECISION_ARTIFACT_FORBIDDEN_FIELDS"):
            _envelope(**{name: 1})
    assert "trade_intent" in da.FORBIDDEN_FIELDS


# ------------------------------------------------------------- fingerprint rule


def test_decision_fingerprint_binds_the_declared_payload():
    art = _envelope()
    assert art.decision_fingerprint == da.decision_fingerprint(art.fingerprint_payload())
    with pytest.raises(ValidationError, match="DECISION_FINGERPRINT_MISMATCH"):
        _envelope(decision_fingerprint="b" * 64)


def test_decision_fingerprint_is_self_excluding_and_sensitive():
    base = _envelope()
    assert "decision_fingerprint" not in base.fingerprint_payload()
    other = _envelope(requested_model="jev-1.13-free")
    assert other.decision_fingerprint != base.decision_fingerprint


def test_decision_canonicalization_is_deterministic_and_explicit():
    assert da.decision_fingerprint({"b": 1, "a": "x"}) == da.decision_fingerprint(
        {"a": "x", "b": 1}
    )
    composed, decomposed = "caf\u00e9", "cafe\u0301"
    assert da.decision_fingerprint({"k": composed}) == da.decision_fingerprint(
        {"k": decomposed}
    )
    assert da.decision_fingerprint({"k": "x"}) != da.decision_fingerprint({"k": "y"})
    with pytest.raises(CanonicalizationError):  # floats are not identity-bearing
        da.decision_fingerprint({"k": 1.5})


def test_response_fingerprint_is_definition_b_over_verbatim_bytes():
    raw = b'{"model":"jev-1.13","answers":{}}\n'
    assert da.response_fingerprint(raw) == hashlib.sha256(raw).hexdigest()
    assert da.response_fingerprint(raw) == da.response_fingerprint(raw)
    assert da.response_fingerprint(raw) != da.response_fingerprint(raw.strip())
    reparsed = json.dumps(json.loads(raw), sort_keys=True, separators=(",", ":")).encode()
    assert da.response_fingerprint(raw) != hashlib.sha256(reparsed).hexdigest()
    with pytest.raises(ValueError, match="RESPONSE_BYTES_REQUIRED"):
        da.response_fingerprint(b"")
    with pytest.raises(ValueError, match="RESPONSE_BYTES_REQUIRED"):
        da.response_fingerprint("json-text")  # type: ignore[arg-type]


def test_request_fingerprint_definition_a_resolves_to_the_frozen_canonicalizer():
    """Definition A must be reproducible by the canonicalizer id declared in the contract."""
    from sigforge.layer2_forecast.forecast_artifact import canonical, sha256_text

    assert da.REQUEST_FINGERPRINT_CANONICALIZER_ID == (
        "sigforge.layer2_forecast.forecast_artifact.canonical"
    )
    request = {"model": "jev-1.13", "state": {"a": 1}, "questions": {"q": {"type": "noul"}}}
    assert sha256_text(canonical(request)) == sha256_text(canonical(request))
    changed = {"model": "jev-1.13", "state": {"a": 2}, "questions": {"q": {"type": "noul"}}}
    assert sha256_text(canonical(request)) != sha256_text(canonical(changed))


# --------------------------------------------------------------- temporal surface


def test_temporal_representation_follows_t2():
    ok = _envelope()
    assert ok.as_of == "2026-08-20T22:00:00.000000Z"
    assert ok.as_of <= ok.data_availability_timestamp <= ok.created_at_utc
    with pytest.raises(ValidationError, match="TEMPORAL_AVAILABILITY_BEFORE_AS_OF_LABEL"):
        _envelope(data_availability_timestamp="2026-08-20T21:00:00Z")
    with pytest.raises(ValidationError, match="TEMPORAL_CREATED_BEFORE_AVAILABILITY"):
        _envelope(created_at_utc="2026-08-20T23:00:00Z")


def test_timestamps_are_canonicalised():
    art = _envelope(as_of="2026-08-20T22:00:00Z")
    assert art.as_of.endswith("Z") and len(art.as_of) == 27


# ------------------------------------------------------ storage identity + scope


def test_response_ref_must_be_derived_from_observation_identity():
    art = _envelope()
    assert art.response_ref.endswith(
        da.observation_relative_path(art.request_fingerprint, art.response_fingerprint)
    )
    with pytest.raises(
        ValidationError, match="RESPONSE_REF_NOT_DERIVED_FROM_OBSERVATION_IDENTITY"
    ):
        _envelope(response_ref="docs/research/rcs-15b/recovery-immutable-evidence/A.json")


def test_contract_exposes_no_research_or_qualification_shortcut():
    source = (REPO / "src/sigforge/contracts/decision_artifact_v1.py").read_text(
        encoding="utf-8"
    )
    for forbidden in (
        "research_evidence",
        "research_result",
        "qualification_result",
        "candidate",
        "certification",
        "production_authority",
    ):
        assert f"import {forbidden}" not in source
        assert f"from sigforge.contracts.{forbidden}" not in source
    assert not [n for n in dir(da) if "qualification" in n.lower()]
    assert not [n for n in dir(da) if "candidate" in n.lower()]


def test_frozen_schema_document_matches_the_model():
    """The published contract surface must not drift from the implemented model."""
    doc = json.loads(SCHEMA_DOC.read_text(encoding="utf-8"))
    assert doc["schema"]["schema_version"] == da.DECISION_ARTIFACT_SCHEMA_VERSION
    assert doc["schema"]["fingerprint_rule_schema_version"] == (
        da.FINGERPRINT_RULE_SCHEMA_VERSION
    )
    assert doc["json_schema"] == da.DecisionArtifactV1.model_json_schema()
    assert sorted(doc["forbidden_fields"]) == sorted(da.FORBIDDEN_FIELDS)
    assert doc["fingerprint_rule"]["payload_fields"] == list(
        da.FINGERPRINT_PAYLOAD_FIELDS
    )
    assert doc["fingerprint_rule"]["response"]["canonicalizer_id"] == (
        "verbatim-bytes"
    )


# ------------------------------------------------------- frozen RCS-15B vectors


def test_known_vector_matches_stored_rcs15b_observation():
    """Definition A and B reproduce the fingerprints stored by RCS-15B recovery."""
    if not EVIDENCE.exists():
        pytest.skip("RCS-15B recovery evidence not present in this checkout")
    from sigforge.layer2_forecast.forecast_artifact import canonical, sha256_text

    env = json.loads((EVIDENCE / "A.json").read_text(encoding="utf-8"))
    raw = env["response_raw"].encode("utf-8")
    assert da.response_fingerprint(raw) == env["response_fingerprint"]
    assert sha256_text(canonical(env["request"])) == env["request_fingerprint"]

    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = fixture["validation_state"]
    art = _envelope(
        request_fingerprint=env["request_fingerprint"],
        response_fingerprint=env["response_fingerprint"],
        state_fingerprint=fixture["state_fingerprint"],
        question_schema_fingerprint=fixture["question_schema_fingerprint"],
        question_schema_version=fixture["question_schema_version"],
        as_of=state["as_of"],
        data_availability_timestamp=state["data_availability_timestamp"],
        created_at_utc=env["response_at"],
        resolved_model=env["response_model"],
    )
    assert art.response_ref.endswith(
        f"{env['request_fingerprint']}/{env['response_fingerprint']}.json"
    )
    # the legacy pre-policy evidence file name is NOT the identity path
    legacy = "docs/research/rcs-15b/recovery-immutable-evidence/A.json"
    assert not legacy.endswith(
        da.observation_relative_path(env["request_fingerprint"], env["response_fingerprint"])
    )

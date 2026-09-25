"""P2 observation-builder tests (RCS-15B / Human Decision D-JEV-09-P2).

Offline only: no Jev API, no network, no new observation, no research-plane artifact.
Every negative case must fail CLOSED with an explicit code.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.contracts.canonical_serialization import canonical_timestamp
from sigforge.contracts.decision_artifact_v1 import DecisionArtifactV1
from sigforge.layer2_forecast import decision_artifact_builder as builder

REPO = Path(__file__).resolve().parents[1]
EVID = REPO / "docs/research/rcs-15b/recovery-immutable-evidence"
FIXTURE = REPO / "docs/research/rcs-15/validation-fixture.json"
OBS_PATH = EVID / "A.json"

#: the real 03:58Z batch value recorded in docs/research/rcs-15b/determinism-runs.json:
#: definition A (sha256(canonical(parsed body))) — declared legacy, non-comparable with B.
LEGACY_A_RESPONSE_FINGERPRINT = (
    "baf573d71211635e7e344aa4472eff84f639908e4abba1f9914918e4f440afea"
)


def _bindings(**overrides):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state = fixture["validation_state"]
    values = {
        "forecast_fingerprint": state["forecast_fingerprint"],
        "state_fingerprint": fixture["state_fingerprint"],
        "question_schema_fingerprint": fixture["question_schema_fingerprint"],
        "question_schema_version": fixture["question_schema_version"],
        "as_of": state["as_of"],
        "data_availability_timestamp": state["data_availability_timestamp"],
    }
    values.update(overrides)
    return values


def _observation(**overrides):
    observation = builder.load_observation(OBS_PATH)
    if not overrides:
        return observation
    return observation.model_copy(update=overrides)


def _build(**kwargs):
    params = {"observation": _observation(), **_bindings()}
    params.update(kwargs)
    return builder.build_decision_artifact(**params)


# ------------------------------------------------------------------- happy path


def test_happy_path_builds_valid_decision_artifact():
    artifact = _build()
    assert isinstance(artifact, DecisionArtifactV1)
    assert artifact.kind == "canonical_decision_artifact"
    assert artifact.schema_version == "decision-artifact-v1"
    assert artifact.fingerprint_rule_schema_version == "jev-fingerprint-rule-v1"
    assert len(artifact.decision_fingerprint) == 64


def test_bindings_are_carried_verbatim_from_the_observation():
    observation = _observation()
    artifact = _build()
    assert artifact.request_fingerprint == observation.request_fingerprint
    assert artifact.response_fingerprint == observation.response_fingerprint
    assert artifact.state_fingerprint == observation.state_fingerprint
    assert artifact.question_schema_fingerprint == (
        observation.question_schema_fingerprint
    )
    assert artifact.forecast_fingerprint == observation.state["forecast_fingerprint"]
    assert artifact.provider == observation.provider
    assert artifact.provider_endpoint == observation.provider_endpoint
    assert artifact.requested_model == observation.requested_model
    assert artifact.resolved_model == observation.resolved_model
    assert artifact.as_of == canonical_timestamp(observation.state["as_of"])
    assert artifact.data_availability_timestamp == (
        canonical_timestamp(observation.state["data_availability_timestamp"])
    )


def test_response_ref_is_derived_from_observation_identity():
    artifact = _build()
    assert artifact.response_ref == (
        builder.OBSERVATION_ROOT_DEFAULT
        + "/"
        + artifact.request_fingerprint
        + "/"
        + artifact.response_fingerprint
        + ".json"
    )
    assert artifact.response_ref.startswith(builder.OBSERVATION_ROOT_DEFAULT)


def test_deterministic_across_repeated_builds():
    builds = [_build() for _ in range(3)]
    builds.append(builder.build_decision_artifact(observation=_observation(), **_bindings()))
    for field in (
        "decision_id",
        "response_ref",
        "request_fingerprint",
        "response_fingerprint",
        "decision_fingerprint",
        "created_at_utc",
    ):
        assert len({getattr(a, field) for a in builds}) == 1, field


def test_observation_is_parsed_faithfully():
    raw = json.loads(OBS_PATH.read_text(encoding="utf-8"))
    observation = _observation()
    assert observation.response_fingerprint == raw["response_fingerprint"]
    assert len(observation.response_raw.encode("utf-8")) == len(
        raw["response_raw"].encode("utf-8")
    )
    assert observation.resolved_model == raw["resolved_model"] == "jev-1.13"


# -------------------------------------------------------------- fail-closed paths


def test_missing_response_bytes_fail_closed():
    with pytest.raises(builder.ObservationError, match="RESPONSE_BYTES_REQUIRED"):
        _build(observation=_observation(response_raw=""))


def test_missing_request_binding_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="REQUEST_FINGERPRINT_BINDING_REQUIRED"
    ):
        _build(observation=_observation(request_fingerprint="", request={}))


def test_missing_response_binding_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="RESPONSE_FINGERPRINT_BINDING_REQUIRED"
    ):
        _build(observation=_observation(response_fingerprint=""))


@pytest.mark.parametrize(
    "field", ["provider", "provider_endpoint", "requested_model", "resolved_model"]
)
def test_missing_model_binding_fail_closed(field):
    with pytest.raises(builder.ObservationError, match="MODEL_BINDING_REQUIRED"):
        _build(observation=_observation(**{field: ""}))


def test_missing_forecast_identity_fail_closed():
    with pytest.raises(builder.ObservationError, match="FORECAST_IDENTITY_REQUIRED"):
        _build(forecast_fingerprint="")
    with pytest.raises(builder.ObservationError, match="FORECAST_IDENTITY_MISMATCH"):
        _build(forecast_fingerprint="c" * 64)


def test_missing_state_identity_fail_closed():
    with pytest.raises(builder.ObservationError, match="STATE_IDENTITY_REQUIRED"):
        _build(state_fingerprint="")
    with pytest.raises(builder.ObservationError, match="STATE_IDENTITY_MISMATCH"):
        _build(state_fingerprint="d" * 64)


def test_missing_question_schema_identity_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="QUESTION_SCHEMA_IDENTITY_REQUIRED"
    ):
        _build(question_schema_fingerprint="")
    with pytest.raises(
        builder.ObservationError, match="QUESTION_SCHEMA_IDENTITY_REQUIRED"
    ):
        _build(question_schema_version="")
    with pytest.raises(
        builder.ObservationError, match="QUESTION_SCHEMA_IDENTITY_MISMATCH"
    ):
        _build(question_schema_fingerprint="e" * 64)


def test_temporal_as_of_after_availability_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="TEMPORAL_AS_OF_AFTER_AVAILABILITY"
    ):
        _build(
            observation=_observation(
                state={
                    **_observation().state,
                    "as_of": "2026-08-21T06:00:00Z",
                }
            ),
            as_of="2026-08-21T06:00:00Z",
        )


def test_temporal_availability_after_created_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="TEMPORAL_AVAILABILITY_AFTER_CREATED"
    ):
        _build(
            observation=_observation(response_at="2026-08-20T23:00:00Z"),
        )


def test_temporal_binding_mismatch_fail_closed():
    with pytest.raises(builder.ObservationError, match="TEMPORAL_BINDING_MISMATCH"):
        _build(as_of="2026-08-19T22:00:00Z")
    with pytest.raises(builder.ObservationError, match="TEMPORAL_BINDING_MISMATCH"):
        _build(data_availability_timestamp="2026-08-22T00:00:00Z")


def test_legacy_a_style_response_fingerprint_is_not_promoted():
    observation = _observation(response_fingerprint=LEGACY_A_RESPONSE_FINGERPRINT)
    with pytest.raises(builder.ObservationError, match="RESPONSE_FINGERPRINT_MISMATCH"):
        _build(observation=observation)


def test_request_fingerprint_not_reproducible_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="REQUEST_FINGERPRINT_NOT_REPRODUCIBLE"
    ):
        _build(
            observation=_observation(
                request={**_observation().request, "model": "jev-tampered"}
            )
        )


def test_forbidden_trading_semantics_in_observation_fail_closed():
    with pytest.raises(
        builder.ObservationError, match="OBSERVATION_CARRIES_FORBIDDEN_FIELDS"
    ):
        builder.load_observation_text(
            json.dumps({**json.loads(OBS_PATH.read_text(encoding="utf-8")), "trade_intent": {}})
        )


def test_custom_observation_root_only_changes_the_prefix():
    artifact = _build(observation_root="tmp/observations")
    assert artifact.response_ref.startswith("tmp/observations/")
    assert artifact.response_ref.endswith(
        f"{artifact.request_fingerprint}/{artifact.response_fingerprint}.json"
    )


# ------------------------------------------------------------------- scope guards


def test_builder_has_no_network_or_research_shortcut():
    source = (
        REPO / "src/sigforge/layer2_forecast/decision_artifact_builder.py"
    ).read_text(encoding="utf-8")
    for forbidden in (
        "import requests",
        "import httpx",
        "import urllib",
        "import socket",
        "from urllib",
        "research_evidence",
        "qualification_result",
        "candidate_registry",
    ):
        assert forbidden not in source, forbidden
    assert not [n for n in dir(builder) if "qualification" in n.lower()]


def test_artifact_surface_carries_no_answer_or_authority_field():
    fields = set(DecisionArtifactV1.model_fields)
    for forbidden in (
        "answers",
        "observations",
        "score",
        "noul",
        "choice",
        "position",
        "trade_intent",
        "qualification",
        "candidate",
        "certification",
        "production_authority",
    ):
        assert forbidden not in fields

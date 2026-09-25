"""RCS-16 Tests A-J: DecisionArtifact canonical identity, sensitivity, PT,
forbidden semantics, immutable-observation, qualification fail-closed."""
import pytest

from sigforge.contracts.decision_artifact import (
    DecisionArtifactV1,
    build_decision_artifact,
)
from sigforge.layer2_forecast.jev_adapter import (
    build_jev_request,
    build_jev_state,
    build_question_schema,
)

FORECAST = {
    "forecast_id": "rcs14c-replay-3p0-btcusdt",
    "forecast_fingerprint": "e928e215aa50eec0f55c8926e00528defd96abf6253a2bee8ed309318cfa7068",
    "symbol": "BTCUSDT",
    "venue": "Binance Futures",
    "forecast_frequency": "1h",
    "data_availability_timestamp": "2026-08-21T00:00:00Z",
    "as_of": "2026-08-20T22:00:00Z",
    "forecast_horizon": 24,
    "forecast_value": 72700.0,
    "forecast_direction": "up",
}
CTX = {"note": "controlled validation fixture"}


def _state():
    return build_jev_state(forecast_artifact=FORECAST, research_context=CTX)


def _questions():
    return build_question_schema()


def _answers():
    return {
        "evidence_consistency": {"type": "score", "score": 1.89,
            "probabilities": {"0": 0.03, "1": 0.05, "2": 0.92}, "confidence": 0.83},
        "evidence_sufficiency": {"type": "noul", "noul": 0.49},
        "context_fit": {"type": "choice", "choice": "supportive",
            "probabilities": {"supportive": 0.56, "neutral": 0.23, "adverse": 0.21},
            "confidence": 0.34},
    }


def _artifact(**over):
    state, sfp = _state()
    questions, qfp = _questions()
    req, rfp = build_jev_request(model="jev-1.13", state=state, questions=questions)
    kwargs = dict(
        decision_id="dec-test-001",
        research_unit_ref="(validation fixture — no research unit)",
        hypothesis_id="(none — validation fixture)",
        jev_request_id="req-test-001",
        state=state,
        state_fingerprint=sfp,
        question_schema=questions,
        question_schema_fingerprint=qfp,
        requested_model="jev-1.13",
        resolved_model="jev-1.13.0",
        answers=_answers(),
        probabilities={"evidence_consistency": {"0": 0.03, "1": 0.05, "2": 0.92}},
        confidence={"evidence_consistency": 0.83, "context_fit": 0.34,
                    "evidence_sufficiency": None},
        request_fingerprint=rfp,
        response_fingerprint="resp-fp-test",
        forecast_refs=(FORECAST["forecast_id"],),
        forecast_fingerprints={FORECAST["forecast_id"]: FORECAST["forecast_fingerprint"]},
        provider="opencode_zen",
        provider_endpoint="https://opencode.ai/zen/v1/systemone",
        created_at="2026-09-25T00:00:00Z",
        request_at="2026-09-24T13:00:00Z",
        response_at="2026-09-24T13:00:07Z",
        availability_boundary="2026-08-21T00:00:00Z",
    )
    kwargs.update(over)
    return build_decision_artifact(**kwargs)


def test_a_canonical_identity_stable():
    a1 = _artifact(); a2 = _artifact()
    assert a1.decision_fingerprint() == a2.decision_fingerprint()


def test_b_state_sensitivity():
    a1 = _artifact()
    st = _state()[0]
    st["research_context"]["note"] = "changed"
    sfp = "changed-state-fp"
    a2 = _artifact(state=st, state_fingerprint=sfp)
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_c_question_sensitivity():
    a1 = _artifact()
    q, _ = _questions()
    q["evidence_sufficiency"]["instructions"] += " (changed)"
    s, sfp = _state()
    a2 = _artifact(state=st, question_schema=q, question_schema_fingerprint="changed-qfp")
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_d_model_sensitivity():
    a1 = _artifact()
    a2 = _artifact(resolved_model="jev-1.14.0")
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_e_provider_sensitivity():
    a1 = _artifact()
    a2 = _artifact(provider="typesafe_native")
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_f_response_sensitivity():
    a1 = _artifact()
    a2 = _artifact(response_fingerprint="different-response-fp")
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_g_new_observation_is_new_artifact():
    a1 = _artifact(decision_id="dec-obs-1", response_fingerprint="rfp-1")
    a2 = _artifact(decision_id="dec-obs-2", response_fingerprint="rfp-2")
    assert a1.decision_id != a2.decision_id
    assert a1.decision_fingerprint() != a2.decision_fingerprint()


def test_h_failure_semantics_not_negative_evidence():
    from sigforge.contracts.decision_artifact import (
        FORBIDDEN_FIELDS,
    )
    proj = _artifact().evidence_projection()
    assert proj["qualification_readiness"] == "NOT_READY"
    assert "negative" not in proj["qualification_not_ready_reason"].lower()
    assert FORBIDDEN_FIELDS.isdisjoint(proj)


def test_i_temporal_leakage_rejected():
    bad = dict(FORECAST)
    bad["data_availability_timestamp"] = "2026-08-25T00:00:00Z"
    with pytest.raises(ValueError, match="LOOK_AHEAD"):
        build_jev_state(forecast_artifact=bad, research_context=CTX)


def test_j_forbidden_transaction_semantics_rejected():
    with pytest.raises(ValueError, match="TRADING_SEMANTICS_FORBIDDEN"):
        _artifact(side="LONG")
    answers = _answers()
    answers["context_fit"]["choice"] = "LONG"
    with pytest.raises(ValueError):
        _artifact(answers=answers)


def test_qualification_integration_fail_closed():
    """Jev-derived evidence must NOT be qualification-ready (RCS-16 §15/§16)."""
    proj = _artifact().evidence_projection()
    assert proj["qualification_readiness"] == "NOT_READY"
    assert proj["evidence_grade"] == "PRELIMINARY_OBSERVATION"
    assert proj["resolved_model"] == "jev-1.13.0"
    assert proj["provider"] == "opencode_zen"

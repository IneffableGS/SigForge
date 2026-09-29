"""EVQ-4 tests: canonical event qualification producer."""

from __future__ import annotations

import json

import pytest

from sigforge.application.event_qualification_policy import (
    FROZEN_EVENT_QUALIFICATION_POLICY,
    EventQualificationPolicyError,
)
from sigforge.application.event_qualification_producer import (
    EVIDENCE_FINGERPRINT_KEY,
    EventQualificationError,
    produce_event_qualification,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
)


def _series(n: int, mean: float) -> list[float]:
    base = [mean - 4.0, mean - 1.0, mean + 1.0, mean + 4.0]
    return [base[i % 4] for i in range(n)]


def _kwargs(**over: object) -> dict:
    args: dict = {
        "policy": dict(FROZEN_EVENT_QUALIFICATION_POLICY),
        "research_unit_ref": "unit-evq4",
        "research_unit_identity_sha256": "1" * 64,
        "research_unit_lock_sha256": "2" * 64,
        "hypothesis_ref": "hyp-evq4",
        "dataset_ref": "dataset-evq4",
        "evidence_fingerprint": "e" * 64,
        "cost_notional_usdt": 10.0,
        "cost_funding_rate": None,
        "long_returns_bps": _series(60, 35.0),
        "short_returns_bps": _series(60, 35.0),
        "bootstrap_r": 2000,
        "produced_at_utc": "",
    }
    args.update(over)
    return args


def test_valid_producer_qualified() -> None:
    result = produce_event_qualification(**_kwargs())
    assert result.qualification_status == "QUALIFIED"
    assert result.claim_status == "NOT_APPLICABLE"
    assert result.criterion_results == {
        "oos": "PASS",
        "robustness": "PASS",
        "replication": "PASS",
        "multiplicity": "PASS",
    }
    assert result.producer_identity.startswith("sigforge.application.")
    assert result.evidence_refs[EVIDENCE_FINGERPRINT_KEY] == "e" * 64
    blob = json.loads(result.evidence_refs["long"])
    assert blob["verdict"] == "QUALIFIED" and blob["n"] == 60
    assert verify_qualification_result(result).ok


def test_deterministic_same_input() -> None:
    first = produce_event_qualification(**_kwargs())
    second = produce_event_qualification(**_kwargs(produced_at_utc="2030-01-01T00:00:00Z"))
    assert first.result_id == second.result_id


def test_insufficient_short_side() -> None:
    result = produce_event_qualification(**_kwargs(short_returns_bps=_series(5, 35.0)))
    assert result.qualification_status == "INSUFFICIENT"
    assert json.loads(result.evidence_refs["short"])["verdict"] == "INSUFFICIENT"


def test_not_qualified_negative_net() -> None:
    result = produce_event_qualification(**_kwargs(long_returns_bps=_series(60, 5.0)))
    assert result.qualification_status == "NOT_QUALIFIED"
    assert json.loads(result.evidence_refs["long"])["verdict"] == "NOT_QUALIFIED"


def test_persistence_round_trip(tmp_path) -> None:
    result = produce_event_qualification(**_kwargs())
    store = QualificationResultStore.from_root(tmp_path / "q")
    target = store.write(result, tmp_path / "q" / "qualification_result.json")
    loaded = store.find_by_id(result.result_id)
    assert loaded == result
    assert verify_qualification_result(loaded, store).ok
    assert target.is_file()


def test_missing_policy_no_default() -> None:
    with pytest.raises(EventQualificationPolicyError):
        produce_event_qualification(**_kwargs(policy=None))


def test_wrong_policy_no_fallback() -> None:
    policy = dict(FROZEN_EVENT_QUALIFICATION_POLICY)
    policy["min_n_per_direction"] = 30
    with pytest.raises(EventQualificationPolicyError):
        produce_event_qualification(**_kwargs(policy=policy))


def test_missing_evidence_rejected() -> None:
    with pytest.raises(EventQualificationError, match="EVENT_EVIDENCE_MISSING"):
        produce_event_qualification(**_kwargs(long_returns_bps=None))
    with pytest.raises(EventQualificationError, match="EVENT_EVIDENCE_MISSING"):
        produce_event_qualification(**_kwargs(evidence_fingerprint=""))


def test_invalid_population_rejected() -> None:
    with pytest.raises(EventQualificationError, match="EVENT_POPULATION"):
        produce_event_qualification(**_kwargs(research_unit_ref=""))
    with pytest.raises(EventQualificationError, match="EVENT_POPULATION"):
        produce_event_qualification(**_kwargs(research_unit_identity_sha256="xyz"))
    with pytest.raises(EventQualificationError, match="EVENT_POPULATION"):
        produce_event_qualification(**_kwargs(research_unit_lock_sha256=""))
    with pytest.raises(EventQualificationError, match="EVENT_POPULATION"):
        produce_event_qualification(**_kwargs(hypothesis_ref=""))
    with pytest.raises(EventQualificationError, match="EVENT_POPULATION"):
        produce_event_qualification(**_kwargs(dataset_ref=""))


def test_invalid_cost_rejected() -> None:
    with pytest.raises(EventQualificationError, match="EVENT_COST_INVALID"):
        produce_event_qualification(**_kwargs(cost_notional_usdt=0.0))
    with pytest.raises(EventQualificationError, match="EVENT_COST_INVALID"):
        produce_event_qualification(**_kwargs(cost_notional_usdt=-5.0))
    with pytest.raises(EventQualificationError, match="EVENT_COST_INVALID"):
        produce_event_qualification(**_kwargs(cost_funding_rate=float("nan")))


def test_invalid_bootstrap_config_rejected() -> None:
    with pytest.raises(EventQualificationError, match="EVENT_BOOTSTRAP_CONFIG"):
        produce_event_qualification(**_kwargs(bootstrap_r=1999))
    with pytest.raises(EventQualificationError, match="EVENT_BOOTSTRAP_CONFIG"):
        produce_event_qualification(**_kwargs(bootstrap_r=True))

"""Gate 1 — Futures Measurement Identity & Scope artifact verification.

Every fingerprint is recomputed from the artifact bytes, so any hand-edit of
an approved value fails here. The immutable Spot line is only ever *compared
against*, never read into the Futures plane.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from sigforge.application.bootstrap_measurement_service import (
    REAL_MEASUREMENT_AUTHORIZED,
)
from sigforge.application.futures_account_scope import (
    CANONICAL_ACCOUNT_SCOPE_APPROVED,
    account_scope_evidence,
)
from sigforge.application.futures_bbo_deployment import BBO_CAPTURE_AUTHORIZED
from sigforge.application.futures_measurement_lifecycle import (
    DECLARED_PROTOCOL_METADATA,
    FuturesMeasurementAuthorization,
)
from sigforge.application.futures_research_identity import (
    FINAL_IDENTITY_APPROVED,
)
from sigforge.contracts.bootstrap_measurement_dataset import (
    economic_edge_identity_payload,
)
from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.contracts.futures_measurement import MeasurementIdentity

UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
SPOT_DIR = Path("docs/research/BM-EDGE-ROUNDTRIP-1")
REF = "BM-EDGE-FUTURES-ROUNDTRIP-1"


def _artifact(name: str) -> dict:
    return json.loads((UNIT_DIR / name).read_text(encoding="utf-8"))


def _artifact_fp(payload: dict) -> str:
    """The resolver convention (JSON numbers allowed) for lock/admission."""
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def test_gate_constants_are_in_the_approved_state() -> None:
    assert FINAL_IDENTITY_APPROVED is True
    assert CANONICAL_ACCOUNT_SCOPE_APPROVED is True
    assert BBO_CAPTURE_AUTHORIZED is True
    assert REAL_MEASUREMENT_AUTHORIZED is False


def test_the_full_gate_1_artifact_set_exists() -> None:
    expected = {
        "admission.json",
        "identity.json",
        "lock.json",
        "authorization.json",
        "dataset_declaration.json",
    "identity_binding.json",
    "account_scope_rule.json",
    "account_scope_facts.json",
    "account_scope_binding.json",
        "bbo_policy.json",
        "t4_final_declaration.json",
        # Human Decision 2026-09-26 (Decision B = APPROVE, P2 = alpha): the T4
        # remediation artifacts of the same unit directory.
        "measurement_dataset_declaration.json",
        "dataset_identity.json",
        "research_dataset_identity_binding.json",
    }
    assert {p.name for p in UNIT_DIR.iterdir() if p.is_file()} == expected


def test_admission_fingerprint_and_approved_scope() -> None:
    admission = _artifact("admission.json")
    expected_sha = admission.pop("admission_sha256")
    assert _artifact_fp(admission) == expected_sha
    assert admission["research_unit_id"] == REF
    assert admission["data_universe"]["market"] == "USDT-M_FUTURES"
    assert admission["data_universe"]["symbols"] == ["BTCUSDT", "ETHUSDT"]
    assert admission["budget"] == {
        "tests_conducted_max": 0,
        "tests_conducted_max_rationale": admission["budget"][
            "tests_conducted_max_rationale"
        ],
        "measurement_attempt_cap": 60,
        "valid_sample_target": 50,
        "maximum_open_measurement": 1,
        "maximum_capital_usdt": "50",
        "automatic_loop": False,
    }
    assert admission["measurement_window"]["start_utc"] == "PENDING_GATE_2"


def test_lock_fingerprint_binds_the_admission_and_the_identity() -> None:
    admission = _artifact("admission.json")
    lock = _artifact("lock.json")
    expected_sha = lock.pop("lock_sha256")
    assert _artifact_fp(lock) == expected_sha
    assert lock["research_unit_id"] == REF
    assert lock["identity_state"] == "FROZEN"
    assert lock["classification_state"] == "FINAL"
    assert lock["lock_state"] == "LOCKED"
    assert lock["admission_sha256"] == admission["admission_sha256"]
    assert lock["identity_sha256"] == _artifact("identity.json")["identity_sha256"]


def test_identity_payload_recomputes_the_identity_sha256() -> None:
    identity = _artifact("identity.json")
    payload = identity["identity_payload"]
    expected = economic_edge_identity_payload(
        hypothesis_family_id=payload["hypothesis_family_id"],
        factor_family_ids=tuple(payload["factor_family_ids"]),
        strategy_logic_fingerprint=payload["strategy_logic_fingerprint"],
        research_timeframe=payload["research_timeframe"],
        strategy_timeframe=payload["strategy_timeframe"],
    )
    assert payload == expected
    assert identity["identity_sha256"] == fingerprint(expected)
    assert identity["research_unit_ref"] == REF
    assert identity["materialized"] is True
    assert payload["hypothesis_family_id"] == "EXECUTION_ECONOMIC_EDGE"
    assert payload["strategy_logic_fingerprint"] == "NOT_APPLICABLE"
    assert payload["factor_family_ids"] == []


def test_identity_carries_the_declared_protocol_metadata() -> None:
    assert _artifact("identity.json")["protocol_metadata"] == (
        DECLARED_PROTOCOL_METADATA
    )


def test_bm_auth_2_record_is_accepted_by_the_lifecycle() -> None:
    record = _artifact("authorization.json")
    authorization = FuturesMeasurementAuthorization.from_approved_record(record)
    assert authorization.approved is True
    assert authorization.authorization_fingerprint == authorization.computed_fingerprint
    assert record["maximum_capital"] == "50"
    assert record["valid_sample_target"] == 50
    assert record["attempt_cap"] == 60
    assert record["maximum_concurrent_open_measurement"] == 1
    assert record["symbol_allowlist"] == ["BTCUSDT", "ETHUSDT"]
    assert record["venue_minimum_notional"] == {"BTCUSDT": "50", "ETHUSDT": "20"}
    assert record["window_start_utc"] == "PENDING_GATE_2"


def test_dataset_declaration_fingerprint_is_the_dataset_identity() -> None:
    declaration = _artifact("dataset_declaration.json")
    expected = declaration.pop("dataset_identity_fingerprint")
    assert fingerprint(declaration) == expected
    assert declaration["research_unit_ref"] == REF
    assert declaration["procedure_contract_version"] == "bm-economic-edge-roundtrip-v1"
    assert declaration["canonical_scope"]["maximum_capital"] == "50"


def test_identity_binding_matches_the_lifecycle_identity_contract() -> None:
    binding = _artifact("identity_binding.json")
    identity = MeasurementIdentity(
        research_unit_ref=binding["research_unit_ref"],
        lock_sha256=binding["lock_sha256"],
        dataset_identity_fingerprint=binding["dataset_identity_fingerprint"],
        hypothesis_identity_fingerprint=binding["hypothesis_identity_fingerprint"],
    )
    assert identity.identity == binding["measurement_identity_sha256"]
    assert binding["research_unit_ref"] == REF
    assert binding["authorization_id"] == "BM-AUTH-2"
    lock = _artifact("lock.json")
    declaration = _artifact("dataset_declaration.json")
    assert binding["lock_sha256"] == lock["lock_sha256"]
    assert (
        binding["dataset_identity_fingerprint"]
        == declaration["dataset_identity_fingerprint"]
    )


def test_account_scope_rule_is_proven_and_evidence_stays_fail_closed() -> None:
    rule = _artifact("account_scope_rule.json")
    assert rule["canonical_account_scope_approved"] is True
    assert rule["status"] == "RULE_APPROVED_SCOPE_PROVEN"
    assert len(rule["proven_requires_all_evidence"]) == 8
    evidence = account_scope_evidence(
        facts={
            "environment": "MAINNET",
            "credential_fingerprint": "feb7613d5785bd62",
            "futures_permission": True,
            "can_trade": True,
            "wallet_usdt": "120",
            "available_margin_usdt": "120",
            "position_mode": "HEDGE",
            "margin_mode": "CROSS",
            "leverage": 20,
        }
    )
    assert evidence.proven is False
    assert evidence.reasons == (
        "ACCOUNT_SCOPE_NOT_CANONICAL",
        "ACCOUNT_SCOPE_UNPROVEN",
    )


def test_account_scope_binding_matches_the_gate1_rule_and_facts() -> None:
    from sigforge.application.futures_account_scope import canonical_binding_from_record

    facts = _artifact("account_scope_facts.json")
    binding = _artifact("account_scope_binding.json")
    rule = _artifact("account_scope_rule.json")

    assert binding["facts_fingerprint"] == facts["facts_fingerprint"]
    observed_scope = {
        key: value
        for key, value in binding["scope_definition"].items()
        if key != "credential_fingerprint"
    }
    rule_scope = {
        key: value
        for key, value in rule["scope_definition"].items()
        if key != "credential_fingerprint"
    }
    assert observed_scope == rule_scope
    assert binding["scope_definition"]["credential_fingerprint"] == (
        facts["facts"]["credential_fingerprint"]
    )
    loaded = canonical_binding_from_record(binding)
    assert loaded is not None
    assert loaded.account_scope_ref == "FUT-ACCT-SCOPE-1"
    # A tampered fingerprint payload must not resolve to a binding.
    tampered = {**binding, "binding_inputs": {**binding["binding_inputs"], "credential_fingerprint": "00000000"}}
    assert canonical_binding_from_record(tampered) is None


def test_bbo_policy_matches_the_deployment_module() -> None:
    from sigforge.application.futures_bbo_deployment import BBO_POLICY

    policy = _artifact("bbo_policy.json")
    assert policy["authority_clock"] == "local_receive_time" == (
        BBO_POLICY["authority_clock"]
    )
    assert policy["required_legs"] == ["entry", "exit"]
    assert policy["forbidden_backfill"] == [
        "zero",
        "current_quote",
        "estimated_quote",
        "synthetic_quote",
        "fallback_quote",
    ]
    assert policy["capture_authorized"] is True
    assert policy["continuous_capture"] == "BOUNDED_MEASUREMENT_WINDOW"


def test_t4_final_declaration_fixes_the_sample_1_window() -> None:
    from sigforge.contracts.bootstrap_measurement_dataset import (
        dataset_declaration_payload,
    )
    from sigforge.contracts.canonical_serialization import fingerprint

    t4 = _artifact("t4_final_declaration.json")
    gate1 = _artifact("dataset_declaration.json")

    payload = dataset_declaration_payload(
        research_unit_ref=t4["research_unit_ref"],
        research_unit_lock_sha256=t4["research_unit_lock_sha256"],
        research_unit_identity_sha256=t4["research_unit_identity_sha256"],
        hypothesis_mapping_fingerprint=t4["hypothesis_mapping_fingerprint"],
        procedure_identity=t4["procedure_identity"],
        inclusion_contract_identity=t4["inclusion_contract_identity"],
        exclusion_contract_identity=t4["exclusion_contract_identity"],
        economic_measurement_contract_identity=(
            t4["economic_measurement_contract_identity"]
        ),
        scope=t4["canonical_scope"],
        universe_binding_semantics=t4["universe_binding_semantics"],
        dataset_provenance=t4["dataset_provenance"],
    )
    assert fingerprint(payload) == t4["t4_fingerprint"]
    assert t4["canonical_scope"]["window_start_utc"] == "2026-09-23T12:40:48Z"
    assert t4["canonical_scope"]["window_end_utc"] == "2026-09-24T12:40:48Z"
    assert t4["dataset_provenance"]["gate1_dataset_declaration_fingerprint"] == (
        gate1["dataset_identity_fingerprint"]
    )


def test_the_spot_line_stays_untouched_and_unrelated() -> None:
    before = {
        path.name: path.read_bytes()
        for path in sorted(SPOT_DIR.iterdir())
        if path.is_file()
    }
    spot_lock = json.loads((SPOT_DIR / "lock.json").read_text(encoding="utf-8"))
    futures_lock = _artifact("lock.json")
    assert spot_lock["research_unit_id"] == "BM-EDGE-ROUNDTRIP-1"
    assert futures_lock["research_unit_id"] == REF
    assert futures_lock["identity_sha256"] != spot_lock["identity_sha256"]
    assert futures_lock["lock_sha256"] != spot_lock["lock_sha256"]
    after = {
        path.name: path.read_bytes()
        for path in sorted(SPOT_DIR.iterdir())
        if path.is_file()
    }
    assert before == after


def test_the_measurement_runtime_still_refuses_real_submission() -> None:
    from sigforge.application.futures_measurement_runtime import (
        REAL_MEASUREMENT_NOT_AUTHORIZED,
        FuturesMeasurementRuntime,
        FuturesMeasurementRuntimeError,
    )

    runtime = FuturesMeasurementRuntime(filters={})
    assert runtime.real_measurement_authorized is False
    with pytest.raises(FuturesMeasurementRuntimeError, match=REAL_MEASUREMENT_NOT_AUTHORIZED):
        runtime.submit_entry({"symbol": "BTCUSDT"})

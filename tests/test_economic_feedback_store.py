"""Synthetic isolated EconomicSample records; no real fills or production evidence."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest

from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.lifecycle_identity import LifecycleIdentity

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
H4 = "d" * 64


def _sample(*, funding: str = "0.05") -> EconomicSample:
    entry = EconomicExecutionEvent(
        event_role="ENTRY",
        provenance="REAL_EXCHANGE_FILL",
        event_ts="2026-01-01T00:00:00.000000Z",
        price_vwap=Decimal("100"),
        qty=Decimal("2"),
        components=("synthetic-entry",),
        source_ref={"fill_id": "synthetic-entry", "source_kind": "test-only"},
    )
    exit_event = EconomicExecutionEvent(
        event_role="EXIT",
        provenance="REAL_EXCHANGE_FILL",
        event_ts="2026-01-01T01:00:00.000000Z",
        price_vwap=Decimal("105"),
        qty=Decimal("2"),
        components=("synthetic-exit",),
        source_ref={"fill_id": "synthetic-exit", "source_kind": "test-only"},
    )
    funding_value = Decimal(funding)
    net_pnl = Decimal("9.7") - funding_value
    return EconomicSample(
        research_unit_ref="UNIT-TEST-ONLY",
        lock_sha256=H1,
        dataset_identity_fingerprint=H2,
        hypothesis_identity_fingerprint=H3,
        economic_unit_version="test-economic-unit-v1",
        lifecycle_identity=LifecycleIdentity(
            lifecycle_grouping_rule_ref="test-pairing-v1",
            symbol="TEST/USDT",
            side="long",
            entry_components=("synthetic-entry",),
            exit_components=("synthetic-exit",),
        ),
        entry_event=entry,
        exit_event=exit_event,
        entry_notional=Decimal("200"),
        gross_pnl=Decimal("10"),
        fee=Decimal("0.2"),
        slippage=Decimal("0.1"),
        funding=funding_value,
        net_pnl=net_pnl,
        net_bps=(net_pnl / Decimal("200") * Decimal("10000")),
        state="COMPLETE",
        reason_code="",
        provenance="REAL_EXCHANGE_FILL",
    )


def _api():
    assert importlib.util.find_spec("sigforge.contracts.economic_feedback") is not None, (
        "versioned economic feedback contracts are missing"
    )
    assert importlib.util.find_spec("sigforge.application.economic_feedback_store") is not None, (
        "persistent economic feedback store is missing"
    )
    from sigforge.application.economic_feedback_store import (
        EconomicFeedbackStore,
        EconomicFeedbackStoreError,
    )
    from sigforge.contracts.economic_feedback import (
        EconomicFeedbackFindingV1,
        EconomicFeedbackIntentV1,
        EconomicFeedbackTargetBasisV1,
    )

    return (
        EconomicFeedbackStore,
        EconomicFeedbackStoreError,
        EconomicFeedbackFindingV1,
        EconomicFeedbackIntentV1,
        EconomicFeedbackTargetBasisV1,
    )


def test_versioned_feedback_contract_and_store_are_available() -> None:
    _api()


def test_snapshot_fingerprint_covers_economics_excluded_from_sample_identity(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")
    original = _sample(funding="0.05")
    revised = _sample(funding="0.15")

    assert original.economic_sample_id == revised.economic_sample_id
    first = store.record_sample(original)[0]
    second = store.record_sample(revised)[0]
    assert first.sample_snapshot_fingerprint != second.sample_snapshot_fingerprint
    assert first.finding_id != second.finding_id
    assert first.economic_sample_id == second.economic_sample_id

def test_record_persists_full_sample_finding_and_pending_intent(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")

    finding, intent = store.record_sample(_sample())

    assert finding.sample_snapshot.model_dump(mode="json") == _sample().model_dump(mode="json")
    assert finding.sample_snapshot_fingerprint
    assert intent.finding_id == finding.finding_id
    assert intent.economic_sample_id == finding.economic_sample_id
    assert intent.sample_snapshot_fingerprint == finding.sample_snapshot_fingerprint
    assert intent.target_resolution_status == "UNRESOLVED"
    assert intent.target_resolution_basis is None
    assert intent.human_review_status == "PENDING_HUMAN_REVIEW"
    assert store.find_finding(finding.finding_id) == finding
    assert store.find_intent(intent.intent_id) == intent
    assert store.pending_intents() == (intent,)
    assert store.counts() == {"findings": 1, "intents": 1}


def test_repeated_submission_is_idempotent(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")

    first = store.record_sample(_sample())
    repeated = store.record_sample(_sample())

    assert repeated == first
    assert store.counts() == {"findings": 1, "intents": 1}


def test_changed_economics_with_same_sample_identity_is_a_distinct_snapshot(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")

    first = store.record_sample(_sample(funding="0.05"))
    revised = store.record_sample(_sample(funding="0.15"))

    assert first[0].economic_sample_id == revised[0].economic_sample_id
    assert first[0].sample_snapshot_fingerprint != revised[0].sample_snapshot_fingerprint
    assert first[0].finding_id != revised[0].finding_id
    assert first[1].intent_id != revised[1].intent_id
    assert store.counts() == {"findings": 2, "intents": 2}


def test_explicit_target_basis_is_persisted_but_never_marked_verified(tmp_path) -> None:
    Store, _, _, _, TargetBasis = _api()
    basis = TargetBasis(
        mapping_ref="synthetic-mapping-test-only",
        mapping_fingerprint=H4,
        hypothesis_id="TEST-HYPOTHESIS",
        symbol="TEST/USDT",
        timeframe="1h",
        bars=120,
        research_unit_ref="UNIT-TEST-ONLY",
    )
    store = Store(tmp_path / "economic-feedback.sqlite3")

    finding, intent = store.record_sample(_sample(), target_resolution_basis=basis)

    assert intent.finding_id == finding.finding_id
    assert intent.target_resolution_basis == basis
    assert intent.target_resolution_status == "UNVERIFIED"
    assert intent.human_review_status == "PENDING_HUMAN_REVIEW"
    assert store.find_intent(intent.intent_id) == intent


def test_id_collision_fails_closed(monkeypatch, tmp_path) -> None:
    Store, StoreError, _, _, _ = _api()
    import sigforge.contracts.economic_feedback as feedback_contract

    store = Store(tmp_path / "economic-feedback.sqlite3")
    monkeypatch.setattr(feedback_contract, "fingerprint", lambda _payload: "f" * 64)
    store.record_sample(_sample(funding="0.05"))

    with pytest.raises(StoreError, match="RECORD_ID_COLLISION"):
        store.record_sample(_sample(funding="0.15"))


def test_partial_write_rolls_back_and_retry_recovers(tmp_path) -> None:
    Store, StoreError, _, _, _ = _api()
    db_path = tmp_path / "economic-feedback.sqlite3"
    store = Store(db_path)
    sample = _sample()
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TRIGGER fail_intent_insert
            BEFORE INSERT ON economic_feedback_records
            WHEN NEW.record_kind = 'intent'
            BEGIN SELECT RAISE(ABORT, 'injected intent write failure'); END
            """
        )

    with pytest.raises(StoreError, match="TRANSACTION_FAILED"):
        store.record_sample(sample)
    assert store.counts() == {"findings": 0, "intents": 0}

    with sqlite3.connect(db_path) as connection:
        connection.execute("DROP TRIGGER fail_intent_insert")
    finding, intent = store.record_sample(sample)
    assert store.find_finding(finding.finding_id) == finding
    assert store.find_intent(intent.intent_id) == intent
    assert store.counts() == {"findings": 1, "intents": 1}


def test_concurrent_duplicate_submission_is_idempotent(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    db_path = tmp_path / "economic-feedback.sqlite3"
    barrier = Barrier(6)

    def submit(_index: int):
        local_store = Store(db_path)
        barrier.wait(timeout=10)
        return local_store.record_sample(_sample())

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(submit, range(6)))

    assert all(result == results[0] for result in results)
    assert Store(db_path).counts() == {"findings": 1, "intents": 1}


def test_persisted_record_metadata_is_stable_for_idempotent_retry(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")
    finding, _intent = store.record_sample(_sample())

    first = store.record_metadata("finding", finding.finding_id)
    store.record_sample(_sample())
    repeated = store.record_metadata("finding", finding.finding_id)

    assert first == repeated
    assert first.recorded_at_utc.endswith("+00:00")


def test_intent_record_source_link_tampering_fails_closed(tmp_path) -> None:
    Store, _, _, _, _ = _api()
    db_path = tmp_path / "economic-feedback.sqlite3"
    store = Store(db_path)
    _finding, intent = store.record_sample(_sample())
    with sqlite3.connect(db_path) as connection:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """UPDATE economic_feedback_records SET source_finding_id = ?
                   WHERE record_kind = 'intent' AND record_id = ?""",
                ("0" * 64, intent.intent_id),
            )

    assert store.find_intent(intent.intent_id) == intent



def test_human_review_record_stays_pending_without_authorized_release_contract(tmp_path) -> None:
    from pydantic import ValidationError

    Store, _, _, Intent, _ = _api()
    store = Store(tmp_path / "economic-feedback.sqlite3")
    _finding, intent = store.record_sample(_sample())
    payload = intent.model_dump()
    payload["human_review_status"] = "APPROVED"
    payload["review_record_ref"] = "fabricated-review-test-only"

    with pytest.raises(ValidationError):
        Intent.model_validate(payload)
    assert intent.human_review_status == "PENDING_HUMAN_REVIEW"
    assert intent.review_record_ref is None
    assert intent.release_record_ref is None

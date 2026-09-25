"""Declaration-plane attempt ledger (HG-1 Attempt #2 capability C).

Consumption = entry execution submission (HG-BM-04B semantics bound through
``procedure_identity``), never refunded.  These tests pin the replay guard, the
append-only/derived-count discipline, the crash cases on both sides of the submission
boundary and the reconstructed Attempt #1 row.
"""

from __future__ import annotations

import json

import pytest

from sigforge.application.futures_measurement_attempt_store import (
    CONSUMING_STATES,
    PROVENANCE_RECONSTRUCTED,
    STATE_ABORTED,
    STATE_COMPLETE,
    STATE_RESERVED,
    STATE_SUBMITTED,
    STATE_SUBMITTING,
    AttemptAlreadyConsumedError,
    AttemptLedgerError,
    FuturesMeasurementAttemptStore,
)

UNIT = "BM-EDGE-FUTURES-ROUNDTRIP-1"
FP = "40a56014288be650246f190e151d8ca8c04692a3b4f97bbccef6a5942dd04705"
AUTH = "HG-1-SOLUSDT-1"


def _store(tmp_path) -> FuturesMeasurementAttemptStore:
    return FuturesMeasurementAttemptStore(UNIT, root=tmp_path)


def _guard(store: FuturesMeasurementAttemptStore, *, cap: int = 1, fp: str = FP, auth: str = AUTH):
    return store.guard(
        declaration_fingerprint=fp,
        authorization_id=auth,
        attempt_cap=cap,
        symbol="SOLUSDT",
        declaration_path="declarations/r3.json",
        recorded_at_utc="2026-09-26T00:00:00Z",
    )


def test_reserved_attempt_is_not_consumed_and_a_retry_is_allowed(tmp_path):
    """Crash before the submission boundary: nothing was sent, nothing consumed."""
    store = _store(tmp_path)
    first = _guard(store)
    assert first["state"] == STATE_RESERVED
    assert first["consumed"] is False
    assert first["attempt_id"] == f"{AUTH}#1"
    assert store.consumed_count(FP, AUTH) == 0
    assert store.attempt_crossed_submission(first) is False

    second = _guard(store)
    assert second["attempt_id"] == f"{AUTH}#2"
    assert second["attempt_ordinal"] == 2
    assert store.consumed_count(FP, AUTH) == 0


def test_replay_is_denied_once_the_attempt_crossed_the_submission_boundary(tmp_path):
    store = _store(tmp_path)
    attempt = _guard(store)
    store.mark(attempt, STATE_SUBMITTING, recorded_at_utc="2026-09-26T00:00:01Z")
    assert store.attempt_crossed_submission(attempt) is True
    assert store.consumed_count(FP, AUTH) == 1
    with pytest.raises(AttemptAlreadyConsumedError, match="ATTEMPT_ALREADY_CONSUMED"):
        _guard(store)
    # the ledger itself is unchanged by a denied guard (no new row)
    assert len(store.rows()) == 2


def test_aborted_and_complete_attempts_stay_consumed(tmp_path):
    for terminal in (STATE_ABORTED, STATE_COMPLETE):
        other = FuturesMeasurementAttemptStore(UNIT, root=tmp_path / terminal)
        attempt = _guard(other)
        other.mark(attempt, STATE_SUBMITTING)
        other.mark(attempt, STATE_SUBMITTED, exchange_order_id="244405184774")
        other.mark(attempt, terminal, failure="X" if terminal == STATE_ABORTED else "")
        assert other.consumed_count(FP, AUTH) == 1
        with pytest.raises(AttemptAlreadyConsumedError):
            _guard(other)
        assert terminal in CONSUMING_STATES


def test_ledger_is_append_only_and_keys_are_independent(tmp_path):
    store = _store(tmp_path)
    attempt = _guard(store)
    store.mark(attempt, STATE_SUBMITTING)
    store.mark(attempt, STATE_SUBMITTED, exchange_order_id="1")
    lines = store.path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    assert [json.loads(line)["state"] for line in lines] == [
        STATE_RESERVED,
        STATE_SUBMITTING,
        STATE_SUBMITTED,
    ]
    assert json.loads(lines[1])["consumed"] is True
    assert json.loads(lines[0])["consumed"] is False
    # a different declaration or authorization is an independent key
    assert _guard(store, fp="b" * 64)["attempt_id"] == f"{AUTH}#1"
    assert _guard(store, auth="HG-1-SOLUSDT-2")["attempt_id"] == "HG-1-SOLUSDT-2#1"


def test_attempt_cap_above_one_needs_all_attempts_spent(tmp_path):
    store = _store(tmp_path)
    first = _guard(store, cap=2)
    store.mark(first, STATE_SUBMITTING)
    second = _guard(store, cap=2)
    assert second["attempt_ordinal"] == 2
    store.mark(second, STATE_SUBMITTING)
    with pytest.raises(AttemptAlreadyConsumedError, match="consumed=2:cap=2"):
        _guard(store, cap=2)


def test_incomplete_key_and_bad_cap_fail_closed(tmp_path):
    store = _store(tmp_path)
    with pytest.raises(AttemptLedgerError, match="ATTEMPT_LEDGER_KEY_INCOMPLETE"):
        store.guard(declaration_fingerprint="", authorization_id=AUTH, attempt_cap=1)
    with pytest.raises(AttemptLedgerError, match="ATTEMPT_LEDGER_CAP_INVALID"):
        store.guard(declaration_fingerprint=FP, authorization_id=AUTH, attempt_cap=0)
    with pytest.raises(AttemptLedgerError, match="UNIT_REF_MISSING"):
        FuturesMeasurementAttemptStore("", root=tmp_path)


def test_ledger_write_failure_is_fail_closed(tmp_path):
    blocking = tmp_path / "not-a-dir"
    blocking.write_text("x", encoding="utf-8")
    store = FuturesMeasurementAttemptStore(UNIT, root=blocking)
    with pytest.raises(AttemptLedgerError, match="ATTEMPT_LEDGER_FAILURE"):
        _guard(store)


def test_corrupted_ledger_row_is_fail_closed(tmp_path):
    store = _store(tmp_path)
    store.path.parent.mkdir(parents=True, exist_ok=True)
    store.path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(AttemptLedgerError, match="MALFORMED_ROW"):
        store.rows()


# ----------------------------------------------------- Attempt #1 reconstruction


def test_attempt_1_backfill_records_aborted_consumed_with_provenance(tmp_path):
    store = _store(tmp_path)
    row = store.backfill_attempt_1()
    assert row is not None
    assert row["state"] == STATE_ABORTED
    assert row["consumed"] is True
    assert row["authorization_id"] == AUTH
    assert row["declaration_fingerprint"] == FP
    assert row["exchange_order_id"] == "244405184774"  # historical venue truth
    assert row["detail"]["entry_trade_id"] == "3552680183"
    assert row["detail"]["exit_order_id"] == "244405309261"
    assert row["detail"]["exit_trade_id"] == "3552682854"
    assert row["detail"]["position_final_state"] == "FLAT"
    assert row["detail"]["economic_sample"] == "NOT_PRODUCED"
    assert row["detail"]["measurement_complete"] is False
    assert row["provenance"]["source"] == PROVENANCE_RECONSTRUCTED
    assert row["provenance"]["reconstructed_from_incident_record"] is True
    assert row["provenance"]["source_artifact"].endswith(
        "2026-09-25-hg1-attempt1-incident-record.md"
    )
    # never presented as a runtime-generated original row
    assert row["provenance"]["source"] != "runtime"
    # and it can never claim a completed measurement
    blob = json.dumps(row)
    assert "COMPLETE_SAMPLE" not in blob and "ResearchResult" not in blob


def test_attempt_1_backfill_is_idempotent_and_blocks_the_r3_replay(tmp_path):
    store = _store(tmp_path)
    assert store.backfill_attempt_1() is not None
    assert store.backfill_attempt_1() is None  # idempotent, no duplicate row
    assert len(store.rows()) == 1
    assert store.consumed_count(FP, AUTH) == 1
    with pytest.raises(AttemptAlreadyConsumedError):
        _guard(store)

"""WP-01: Intent Submission Ledger 鈥?single-flight intent execution.

Safety property under test:
    same intent_id 鈫?at most one execution submission
    (concurrent / retry / restart / replay all converge to the same guarantee)
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.submission.ledger import (
    SubmissionState,
    IntentSubmissionLedger,
)


def _intent(intent_id: str, symbol: str = "BTC/USDT") -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def test_claim_first_wins(tmp_path):
    """Test A: same intent submitted twice 鈫?only first claim is granted."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-1")
    first = ledger.claim(intent)
    assert first is True
    second = ledger.claim(intent)
    assert second is False


def test_second_claim_returns_existing_state(tmp_path):
    """Duplicate claim surfaces the existing submission state (no blind retry)."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-2")
    assert ledger.claim(intent) is True
    entry = ledger.claim_entry(intent)
    assert entry is not None
    assert entry.state == SubmissionState.RESERVED


def test_ledger_survives_restart(tmp_path):
    """Test C: process restart 鈫?ledger persists 鈫?duplicate submission blocked."""
    db = tmp_path / "ledger.db"
    intent = _intent("sig-3")

    ledger1 = IntentSubmissionLedger(db)
    assert ledger1.claim(intent) is True
    ledger1.mark_submitted(intent.intent_id, client_order_id="cid-3")

    # Simulate a separate process instance re-opening the same DB.
    ledger2 = IntentSubmissionLedger(db)
    assert ledger2.claim(intent) is False
    entry = ledger2.claim_entry(intent)
    assert entry is not None
    assert entry.state == SubmissionState.SUBMITTED


def test_mark_submitted_requires_owner_state(tmp_path):
    """Transition validity: RESERVED -> SUBMITTED is legal."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-4")
    assert ledger.claim(intent) is True
    ledger.mark_submitted(intent.intent_id, client_order_id="cid-4")
    entry = ledger.claim_entry(intent)
    assert entry.state == SubmissionState.SUBMITTED


def test_exchange_timeout_marks_unknown_no_blind_retry(tmp_path):
    """Test D: exchange timeout 鈫?UNKNOWN 鈫?claim again is refused."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-5")
    assert ledger.claim(intent) is True

    # Simulated timeout: OMS raised, outcome unknown.
    ledger.mark_unknown(intent.intent_id, reason="exchange timeout")

    entry = ledger.claim_entry(intent)
    assert entry.state == SubmissionState.UNKNOWN
    # Retry without reconciliation is forbidden (claim refuses).
    assert ledger.claim(intent) is False


def test_reconcile_no_execution_allows_retry(tmp_path):
    """Test E: reconciliation confirms no execution 鈫?retry allowed."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-6")
    assert ledger.claim(intent) is True
    ledger.mark_unknown(intent.intent_id, reason="timeout")

    ledger.resolve_unknown(intent.intent_id, executed=False)
    assert ledger.claim(intent) is True


def test_reconcile_executed_forbids_retry(tmp_path):
    """Test F: reconciliation confirms executed 鈫?retry forbidden."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-7")
    assert ledger.claim(intent) is True
    ledger.mark_unknown(intent.intent_id, reason="timeout")

    ledger.resolve_unknown(intent.intent_id, executed=True, exchange_order_id="ex-7")
    entry = ledger.claim_entry(intent)
    assert entry.state == SubmissionState.SUBMITTED
    assert ledger.claim(intent) is False


def test_different_intents_independent(tmp_path):
    """Test G: different intent_id 鈫?independent submissions allowed."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    assert ledger.claim(_intent("sig-8")) is True
    assert ledger.claim(_intent("sig-9")) is True


def test_failed_state_allows_retry(tmp_path):
    """FAILED (pre-submission hard reject) must not poison future retries."""
    ledger = IntentSubmissionLedger(tmp_path / "ledger.db")
    intent = _intent("sig-10")
    assert ledger.claim(intent) is True
    ledger.mark_failed(intent.intent_id, reason="hard reject")
    entry = ledger.claim_entry(intent)
    assert entry.state == SubmissionState.FAILED
    assert ledger.claim(intent) is True


def test_schema_unique_constraint(tmp_path):
    """Ledger table enforces one row per intent_id at the DB level."""
    db = tmp_path / "ledger.db"
    IntentSubmissionLedger(db)
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO intent_submissions (intent_id, state, created_at, updated_at) "
        "VALUES (?, ?, ?, ?)",
        ("sig-x", SubmissionState.RESERVED.value, "now", "now"),
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO intent_submissions (intent_id, state, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            ("sig-x", SubmissionState.RESERVED.value, "now", "now"),
        )
    conn.close()

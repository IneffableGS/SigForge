"""WP-08F F-2B: partial fill / UNKNOWN / reconcile / restart recovery semantics.

Reuses the WP-01 submission ledger + WP-08B LedgerRecoveryService; asserts the
non-happy recovery lifecycle without touching the network.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService
from sigforge.layer5_execution.submission.ledger import (
    IntentSubmissionLedger,
    SubmissionState,
)


def _intent(intent_id: str) -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f2b",
    )


def _unknown_entry(ledger: IntentSubmissionLedger, intent: TradeIntent) -> None:
    ledger.claim(intent)
    ledger.mark_submitting(intent.intent_id)
    ledger.mark_unknown(intent.intent_id, reason="exchange timeout")


class _QueryExchange:
    """Exchange whose query_order returns a configurable venue order or raises."""

    def __init__(self, order: dict | None = None, *, raises: bool = False) -> None:
        self.order = order
        self.raises = raises
        self.queries: list[tuple] = []

    def query_order(self, symbol: str, *, order_id=None, client_order_id=None):
        self.queries.append((symbol, order_id, client_order_id))
        if self.raises:
            raise TimeoutError("venue timeout")
        return self.order


@pytest.fixture()
def ledger(tmp_path: Path) -> IntentSubmissionLedger:
    return IntentSubmissionLedger(tmp_path / "ledger.db")


# ---------------------------------------------------------------------------
# Partial fill: venue order exists (partially filled) -> reconciled, no retry
# ---------------------------------------------------------------------------


def test_partial_fill_order_reconciles_to_submitted_no_retry(ledger):
    intent = _intent("f2b-partial")
    _unknown_entry(ledger, intent)
    venue_order = {
        "id": "ex-partial",
        "status": "partially_filled",
        "filled": 0.0004,
        "amount": 0.0008,
        "remaining": 0.0004,
    }
    service = LedgerRecoveryService(ledger, _QueryExchange(order=venue_order))
    result = service.reconcile(intent.intent_id, symbol="BTC/USDT")
    assert result is not None
    assert result.resolved_state == "submitted"
    entry = ledger.get(intent.intent_id)
    assert entry is not None
    assert entry.state == SubmissionState.SUBMITTED
    # A partially executed order is still executed: retry must be forbidden.
    assert ledger.claim(intent) is False


# ---------------------------------------------------------------------------
# UNKNOWN stays fail-closed on venue query failure
# ---------------------------------------------------------------------------


def test_unknown_stays_unknown_on_venue_query_failure(ledger):
    intent = _intent("f2b-unknown-fail")
    _unknown_entry(ledger, intent)
    service = LedgerRecoveryService(ledger, _QueryExchange(raises=True))
    result = service.reconcile(intent.intent_id, symbol="BTC/USDT")
    assert result is not None
    assert result.resolved_state is None  # still unknown
    entry = ledger.get(intent.intent_id)
    assert entry is not None
    assert entry.state == SubmissionState.UNKNOWN
    # No venue evidence: retry must remain forbidden.
    assert ledger.claim(intent) is False


# ---------------------------------------------------------------------------
# Query success: executed -> SUBMITTED (no retry); not executed -> FAILED (retry)
# ---------------------------------------------------------------------------


def test_query_found_executed_forbids_retry(ledger):
    intent = _intent("f2b-executed")
    _unknown_entry(ledger, intent)
    service = LedgerRecoveryService(
        ledger, _QueryExchange(order={"id": "ex-1", "status": "closed", "filled": 0.0008})
    )
    result = service.reconcile(intent.intent_id, symbol="BTC/USDT")
    assert result is not None and result.resolved_state == "submitted"
    assert ledger.claim(intent) is False


def test_query_not_found_allows_exactly_one_retry(ledger):
    intent = _intent("f2b-not-executed")
    _unknown_entry(ledger, intent)
    service = LedgerRecoveryService(ledger, _QueryExchange(order=None))
    result = service.reconcile(intent.intent_id, symbol="BTC/USDT")
    assert result is not None and result.resolved_state == "failed"
    entry = ledger.get(intent.intent_id)
    assert entry is not None and entry.state == SubmissionState.FAILED
    # Explicit venue evidence says NOT executed: one retry becomes eligible.
    assert ledger.claim(intent) is True
    # And only one: the retried claim is consumed.
    assert ledger.claim(intent) is False


# ---------------------------------------------------------------------------
# Restart recovery: UNKNOWN survives restart -> reconcile -> READY-consistent
# ---------------------------------------------------------------------------


def test_unknown_survives_reopen_and_reconciles(tmp_path: Path):
    """A reopened ledger (restart) still holds UNKNOWN and can be reconciled."""
    db = tmp_path / "ledger.db"
    ledger = IntentSubmissionLedger(db)
    intent = _intent("f2b-restart")
    _unknown_entry(ledger, intent)
    assert ledger.get(intent.intent_id).state == SubmissionState.UNKNOWN

    # Simulate process restart: reopen the same DB file.
    reopened = IntentSubmissionLedger(db)
    entry = reopened.get(intent.intent_id)
    assert entry is not None and entry.state == SubmissionState.UNKNOWN

    service = LedgerRecoveryService(
        reopened, _QueryExchange(order={"id": "ex-r", "status": "closed", "filled": 0.0008})
    )
    result = service.reconcile(intent.intent_id, symbol="BTC/USDT")
    assert result is not None and result.resolved_state == "submitted"
    assert reopened.get(intent.intent_id).state == SubmissionState.SUBMITTED

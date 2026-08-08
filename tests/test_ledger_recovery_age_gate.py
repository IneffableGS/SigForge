"""Production Hardening P2 F-1: SUBMITTING reconciliation age-gate.

The age-gate closes the race where a venue query (order not yet visible)
could mark an in-flight submission FAILED and enable a retry while the
original submit is still landing. UNKNOWN semantics must stay unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from sigforge.application.trading_runtime import run_ledger_recovery
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService
from sigforge.layer5_execution.submission.ledger import (
    IntentSubmissionLedger,
    SubmissionState,
)

GRACE = 60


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
        thesis_summary="age-gate",
    )


def _env(tmp_path):
    ledger = IntentSubmissionLedger(tmp_path / "submission_ledger.db")
    ex = RecordingExchange(
        balance=Decimal("300"),
        prices={"BTC/USDT": Decimal("100")},
    )
    return ledger, ex


def _mark_submitting(ledger, intent_id: str, *, age_sec: int | None) -> None:
    ledger.claim(_intent(intent_id))
    ledger.mark_submitting(intent_id)
    if age_sec is not None:
        iso = (
            datetime.now(timezone.utc) - timedelta(seconds=age_sec)
        ).isoformat()
        con = ledger._connect()
        con.execute(
            "UPDATE intent_submissions SET updated_at=? WHERE intent_id=?",
            (iso, intent_id),
        )
        con.commit()
        con.close()


def _mark_unknown(ledger, intent_id: str) -> None:
    _mark_submitting(ledger, intent_id, age_sec=None)
    ledger.mark_unknown(intent_id, reason="exchange timeout")


class RecordingExchange(FakeExchange):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.queries: list[str] = []

    def query_order(self, symbol, order_id=None, client_order_id=None):
        self.queries.append(str(client_order_id or order_id))
        return None


class _RepoStub:
    def list_orders(self):
        return [{"client_order_id": "i-orch_entry", "symbol": "BTC/USDT"}]


def test_young_submitting_is_skipped_without_venue_query(tmp_path) -> None:
    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-young", age_sec=10)
    svc = LedgerRecoveryService(
        ledger,
        ex,
        symbol_resolver=lambda e: "BTC/USDT",
    )
    results = svc.reconcile_all()
    assert results == []
    assert ex.queries == []
    assert ledger.get("i-young").state == SubmissionState.SUBMITTING


def test_old_submitting_is_reconciled_when_venue_has_no_order(tmp_path) -> None:
    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-old", age_sec=GRACE + 120)
    svc = LedgerRecoveryService(
        ledger,
        ex,
        symbol_resolver=lambda e: "BTC/USDT",
    )
    results = svc.reconcile_all()
    assert len(results) == 1
    assert results[0].resolved_state == "failed"
    assert ex.queries == ["i-old_entry"]
    assert ledger.get("i-old").state == SubmissionState.FAILED


def test_unknown_young_is_still_reconciled(tmp_path) -> None:
    """UNKNOWN semantics are unchanged: young UNKNOWN entries reconcile."""

    ledger, ex = _env(tmp_path)
    _mark_unknown(ledger, "i-unknown")
    svc = LedgerRecoveryService(
        ledger,
        ex,
        symbol_resolver=lambda e: "BTC/USDT",
    )
    results = svc.reconcile_all()
    assert len(results) == 1
    assert results[0].resolved_state == "failed"
    assert ledger.get("i-unknown").state == SubmissionState.FAILED


def test_min_age_zero_reconciles_young_submitting(tmp_path) -> None:
    """Startup path (fresh process, no in-flight submit) keeps WP-08B behavior."""

    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-startup", age_sec=5)
    svc = LedgerRecoveryService(
        ledger,
        ex,
        symbol_resolver=lambda e: "BTC/USDT",
        min_submitting_age_sec=0,
    )
    results = svc.reconcile_all()
    assert len(results) == 1
    assert ledger.get("i-startup").state == SubmissionState.FAILED


def test_boundary_exactly_grace_seconds_is_reconciled(tmp_path) -> None:
    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-boundary", age_sec=GRACE)
    svc = LedgerRecoveryService(
        ledger,
        ex,
        symbol_resolver=lambda e: "BTC/USDT",
    )
    results = svc.reconcile_all()
    assert len(results) == 1
    assert ledger.get("i-boundary").state == SubmissionState.FAILED


def test_run_ledger_recovery_startup_uses_zero_gate(tmp_path) -> None:
    """run_ledger_recovery(min_submitting_age_sec=0) = startup semantics."""

    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-orch", age_sec=5)
    sf = SimpleNamespace(
        pipeline=SimpleNamespace(
            submission_ledger=ledger,
            exchange=ex,
        ),
        repository=_RepoStub(),
    )
    results = run_ledger_recovery(sf, min_submitting_age_sec=0)
    assert len(results) == 1
    assert ledger.get("i-orch").state == SubmissionState.FAILED


def test_run_ledger_recovery_default_gates_young_submitting(tmp_path) -> None:
    ledger, ex = _env(tmp_path)
    _mark_submitting(ledger, "i-orch2", age_sec=10)
    sf = SimpleNamespace(
        pipeline=SimpleNamespace(
            submission_ledger=ledger,
            exchange=ex,
        ),
        repository=_RepoStub(),
    )
    results = run_ledger_recovery(sf)
    assert results == []
    assert ledger.get("i-orch2").state == SubmissionState.SUBMITTING

"""WP-08B: startup recovery state machine + ledger UNKNOWN reconciliation.

Guarantees:
  * recovery failure -> BLOCKED (service alive, /trade + confirm rejected)
  * UNKNOWN != NOT_EXECUTED (venue query failure stays UNKNOWN)
  * resolve_unknown is atomic/idempotent; retry only after explicit evidence
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.trading_runtime import (
    evaluate_trading_runtime_state,
    runtime_blocked_reason,
    run_ledger_recovery,
    run_trading_startup_recovery,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService
from sigforge.layer5_execution.submission.ledger import (
    IntentSubmissionLedger,
    SubmissionState,
)
from sigforge.persistence.repository import Repository


def _intent(intent_id: str = "i1") -> TradeIntent:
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
        thesis_summary="wp08b",
    )


def _repo_with_truth(tmp_path, *, verified: bool, recovery_state: str = "synced"):
    repo = Repository(tmp_path / "sigforge.db")
    repo.save_execution_truth_state(
        SimpleNamespace(
            truth_verified=verified,
            opens_blocked=not verified,
            recovery_state=recovery_state,
            reconciliation=SimpleNamespace(passed=verified, sev1_count=0),
            recover_count=0,
            symbols_synced=(),
            error=None if verified else "recovery failed",
        )
    )
    return repo


def _env(tmp_path):
    repo = Repository(tmp_path / "sigforge.db")
    ledger = IntentSubmissionLedger(tmp_path / "submission_ledger.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    return repo, ledger, ex


def _unknown_entry(ledger, intent: TradeIntent) -> None:
    ledger.claim(intent)
    ledger.mark_submitting(intent.intent_id)
    ledger.mark_unknown(intent.intent_id, reason="exchange timeout")


def _age_entry(ledger, intent_id: str, seconds: int) -> None:
    """Backdate an entry's updated_at (simulates an elapsed grace period)."""

    iso = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()
    con = ledger._connect()
    con.execute(
        "UPDATE intent_submissions SET updated_at=? WHERE intent_id=?",
        (iso, intent_id),
    )
    con.commit()
    con.close()


# ---------------------------------------------------------------- state machine


def test_state_missing_repo_blocked() -> None:
    st = evaluate_trading_runtime_state(None)
    assert st.phase == "blocked"


def test_state_missing_truth_blocked(tmp_path) -> None:
    repo = Repository(tmp_path / "sigforge.db")
    assert evaluate_trading_runtime_state(repo).phase == "blocked"


def test_state_unverified_blocked(tmp_path) -> None:
    repo = _repo_with_truth(tmp_path, verified=False, recovery_state="failed")
    st = evaluate_trading_runtime_state(repo)
    assert st.phase == "blocked"
    assert st.truth_verified is False


def test_state_verified_ready(tmp_path) -> None:
    repo = _repo_with_truth(tmp_path, verified=True)
    st = evaluate_trading_runtime_state(repo)
    assert st.phase == "ready"
    assert st.truth_verified is True


def test_runtime_blocked_reason_analysis_none() -> None:
    sf = SimpleNamespace(
        settings=SimpleNamespace(profile_role="analysis"),
        repository=None,
    )
    assert runtime_blocked_reason(sf) is None


def test_runtime_blocked_reason_trading_unverified(tmp_path) -> None:
    repo = _repo_with_truth(tmp_path, verified=False)
    sf = SimpleNamespace(
        settings=SimpleNamespace(profile_role="trading"),
        repository=repo,
    )
    assert runtime_blocked_reason(sf) is not None


def test_runtime_blocked_reason_trading_verified_none(tmp_path) -> None:
    repo = _repo_with_truth(tmp_path, verified=True)
    sf = SimpleNamespace(
        settings=SimpleNamespace(profile_role="trading"),
        repository=repo,
    )
    assert runtime_blocked_reason(sf) is None


# ---------------------------------------------------------------- startup recovery


def test_startup_recovery_runs_truth_startup(monkeypatch, tmp_path) -> None:
    from sigforge.application import trading_runtime as tr

    calls: list[str] = []

    class FakeTruthStartup:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def run(self, **kwargs):
            calls.append("run")
            return SimpleNamespace(truth_verified=True)

    monkeypatch.setattr(
        "sigforge.layer5_execution.truth.startup.ExecutionTruthStartup",
        FakeTruthStartup,
    )
    monkeypatch.setattr(tr, "run_ledger_recovery", lambda sf, **kwargs: [])

    repo = Repository(tmp_path / "sigforge.db")
    ledger = IntentSubmissionLedger(tmp_path / "sub.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    pipe = SimpleNamespace(
        oms=SimpleNamespace(repository=repo, exchange=ex),
        position_sync=object(),
        fill_recovery=object(),
        recovery_v0=True,
        submission_ledger=ledger,
        exchange=ex,
    )
    sf = SimpleNamespace(
        pipeline=pipe,
        mode="testnet",
        repository=repo,
        settings=SimpleNamespace(
            profile_role="trading",
            symbols=["BTC/USDT"],
            execution=SimpleNamespace(fill_immutable_v0=True),
        ),
    )
    out = run_trading_startup_recovery(sf)
    assert out["phase"] == "ready"
    assert calls == ["run"]


def test_startup_recovery_blocked_when_not_wired() -> None:
    sf = SimpleNamespace(
        pipeline=None,
        repository=None,
        settings=SimpleNamespace(profile_role="trading"),
    )
    out = run_trading_startup_recovery(sf)
    assert out["phase"] == "blocked"


def test_startup_recovery_blocked_when_recovery_flag_off(tmp_path) -> None:
    pipe = SimpleNamespace(
        oms=object(),
        position_sync=object(),
        fill_recovery=object(),
        recovery_v0=False,
        submission_ledger=None,
        exchange=object(),
    )
    sf = SimpleNamespace(
        pipeline=pipe,
        repository=Repository(tmp_path / "sigforge.db"),
        settings=SimpleNamespace(profile_role="trading", symbols=[]),
    )
    out = run_trading_startup_recovery(sf)
    assert out["phase"] == "blocked"
    assert "recovery" in out["reason"].lower()


# ---------------------------------------------------------------- ledger recovery


def test_unknown_with_venue_order_resolved_submitted(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-executed")
    _unknown_entry(ledger, intent)
    # Venue actually has the order (client_order_id = intent_id_entry)
    ex.create_entry_order(
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        amount=Decimal("0.001"),
        client_order_id="i-executed_entry",
    )
    repo.save_order_status(
        order_id="oms-i-executed-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-executed_entry",
    )
    svc = LedgerRecoveryService(ledger, ex, repo)
    results = svc.reconcile_all()
    assert len(results) == 1
    assert results[0].resolved_state == "submitted"
    assert ledger.get("i-executed").state == SubmissionState.SUBMITTED


def test_unknown_with_no_order_resolved_failed(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-not-executed")
    _unknown_entry(ledger, intent)
    repo.save_order_status(
        order_id="oms-i-not-executed-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-not-executed_entry",
    )
    svc = LedgerRecoveryService(ledger, ex, repo)
    results = svc.reconcile_all()
    assert results[0].resolved_state == "failed"
    assert ledger.get("i-not-executed").state == SubmissionState.FAILED


def test_unknown_with_query_failure_stays_unknown(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-timeout")
    _unknown_entry(ledger, intent)
    repo.save_order_status(
        order_id="oms-i-timeout-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-timeout_entry",
    )

    class RaisingExchange(FakeExchange):
        def query_order(self, symbol, order_id=None, client_order_id=None):
            raise TimeoutError("venue timeout")

    ex_raising = RaisingExchange(
        balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")}
    )
    svc = LedgerRecoveryService(ledger, ex_raising, repo)
    results = svc.reconcile_all()
    assert results[0].resolved_state is None
    assert results[0].error is not None
    assert ledger.get("i-timeout").state == SubmissionState.UNKNOWN


def test_unknown_ambiguous_stays_unknown(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-ambiguous")
    _unknown_entry(ledger, intent)
    repo.save_order_status(
        order_id="oms-i-ambiguous-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-ambiguous_entry",
    )

    class AmbiguousExchange(FakeExchange):
        def query_order(self, symbol, order_id=None, client_order_id=None):
            return [{"id": "o1"}, {"id": "o2"}]

    ex_amb = AmbiguousExchange(
        balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")}
    )
    svc = LedgerRecoveryService(ledger, ex_amb, repo)
    results = svc.reconcile_all()
    assert results[0].resolved_state is None
    assert ledger.get("i-ambiguous").state == SubmissionState.UNKNOWN


def test_submitting_with_order_resolved_submitted(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-submitting")
    ledger.claim(intent)
    ledger.mark_submitting(intent.intent_id)
    # F-1: the SUBMITTING age-gate must not block an entry whose in-flight
    # submission window has elapsed (venue evidence is then safe to use).
    _age_entry(ledger, intent.intent_id, 120)
    ex.create_entry_order(
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        amount=Decimal("0.001"),
        client_order_id="i-submitting_entry",
    )
    repo.save_order_status(
        order_id="oms-i-submitting-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-submitting_entry",
    )
    svc = LedgerRecoveryService(ledger, ex, repo)
    results = svc.reconcile_all()
    assert results[0].resolved_state == "submitted"
    assert ledger.get("i-submitting").state == SubmissionState.SUBMITTED


def test_terminal_states_skipped(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-submitted")
    ledger.claim(intent)
    ledger.mark_submitting(intent.intent_id)
    ledger.mark_submitted("i-submitted", client_order_id="i-submitted_entry")
    svc = LedgerRecoveryService(ledger, ex, repo)
    assert svc.reconcile_all() == []


def test_reconcile_idempotent(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-idem")
    _unknown_entry(ledger, intent)
    ex.create_entry_order(
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        amount=Decimal("0.001"),
        client_order_id="i-idem_entry",
    )
    repo.save_order_status(
        order_id="oms-i-idem-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-idem_entry",
    )
    svc = LedgerRecoveryService(ledger, ex, repo)
    first = svc.reconcile_all()
    second = svc.reconcile_all()
    assert len(first) == 1
    assert second == []
    assert ledger.get("i-idem").state == SubmissionState.SUBMITTED


def test_no_symbol_source_stays_unknown_manual_symbol_works(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-nosym")
    _unknown_entry(ledger, intent)
    ex.create_entry_order(
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        amount=Decimal("0.001"),
        client_order_id="i-nosym_entry",
    )
    svc = LedgerRecoveryService(ledger, ex, repo)
    results = svc.reconcile_all()
    assert results[0].resolved_state is None
    assert "symbol" in (results[0].error or "").lower()
    assert ledger.get("i-nosym").state == SubmissionState.UNKNOWN

    manual = svc.reconcile("i-nosym", symbol="BTC/USDT")
    assert manual is not None
    assert manual.resolved_state == "submitted"


def test_run_ledger_recovery_orchestrator(tmp_path) -> None:
    repo, ledger, ex = _env(tmp_path)
    intent = _intent("i-orch")
    _unknown_entry(ledger, intent)
    ex.create_entry_order(
        symbol="BTC/USDT",
        side="buy",
        order_type="market",
        amount=Decimal("0.001"),
        client_order_id="i-orch_entry",
    )
    repo.save_order_status(
        order_id="oms-i-orch-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id="i-orch_entry",
    )
    sf = SimpleNamespace(
        pipeline=SimpleNamespace(submission_ledger=ledger, exchange=ex),
        repository=repo,
    )
    out = run_ledger_recovery(sf)
    assert out[0]["resolved_state"] == "submitted"


def test_admin_ledger_reconcile_registered() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sigforge.cli.main",
            "admin",
            "ledger-reconcile",
            "--help",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    assert "--intent-id" in proc.stdout
    assert "--symbol" in proc.stdout

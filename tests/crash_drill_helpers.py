"""WP-08C: real OS-process crash/restart drill helpers.

Each ``op_*`` runs in its own Python process over shared SQLite files; crash
ops end with ``os._exit(1)`` (no cleanup, simulating a hard process death).
``FileVenueExchange`` simulates a durable external venue via a JSON file so the
restart process can observe what the exchange had accepted before the crash.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService
from sigforge.persistence.repository import Repository
from tests.conftest import make_paper_trading_context
from tests.integration.spine_fixtures import make_limits


def build_intent(intent_id: str) -> TradeIntent:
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
        thesis_summary="wp08c",
    )


def build_pipeline(db: Path, data_dir: Path):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(db)
    pipe = ExecutionPipeline(
        ex,
        repo,
        make_limits(),
        audit_dir=data_dir / "audit",
        data_dir=data_dir,
        mode="paper",
        risk_guard_v0=True,
        policy_spine_v1=True,
        trading_context=make_paper_trading_context(),
        submission_ledger_v0=True,
    )
    return pipe, ex, repo


class FileVenueExchange(FakeExchange):
    """FakeExchange whose order state is durable (JSON file) across processes."""

    def __init__(self, venue_file: Path, **kwargs) -> None:
        super().__init__(**kwargs)
        self._venue_file = Path(venue_file)

    def query_order(
        self,
        symbol: str,
        *,
        order_id: str | None = None,
        client_order_id: str | None = None,
    ) -> dict | None:
        if not self._venue_file.exists():
            return None
        rows = json.loads(self._venue_file.read_text(encoding="utf-8"))
        for row in rows:
            if client_order_id and row.get("client_order_id") == client_order_id:
                return row
            if order_id and (row.get("id") == order_id or row.get("orderId") == order_id):
                return row
        return None


def _buys(ex) -> int:
    return sum(1 for o in ex._orders.values() if o.get("side") == "buy")


def op_approval_crash(db: str, data_dir: str, approval_id: str) -> int:
    """Window A: confirm approval (persisted) then hard-crash."""
    pipe, ex, _repo = build_pipeline(Path(db), Path(data_dir))
    result = pipe.confirm_and_execute(approval_id)
    print(
        f"CRASH_CONFIRM success={result.success} buys={_buys(ex)}",
        flush=True,
    )
    os._exit(1)


def op_approval_restart(db: str, data_dir: str, approval_id: str) -> int:
    """Window A restart: re-confirm is a terminal no-op; no new execution."""
    pipe, ex, _repo = build_pipeline(Path(db), Path(data_dir))
    first = pipe.confirm_and_execute(approval_id)
    second = pipe.confirm_and_execute(approval_id)
    print(
        f"APPROVAL_RESTART first={first.success} second={second.success} "
        f"buys={_buys(ex)}",
        flush=True,
    )
    return 0


def op_pending_crash(db: str, data_dir: str, intent_id: str) -> int:
    """Pending persistence drill: create pending then hard-crash."""
    pipe, _ex, _repo = build_pipeline(Path(db), Path(data_dir))
    proposal = pipe.propose(build_intent(intent_id))
    print(f"PENDING_CREATED {proposal.approval.approval_id}", flush=True)
    os._exit(1)


def op_pending_restart(
    db: str, data_dir: str, approval_id: str, intent_id: str
) -> int:
    """Pending restart: pending survives; confirm executes exactly once."""
    pipe, ex, _repo = build_pipeline(Path(db), Path(data_dir))
    pending = pipe.list_pending()
    exists = any(a.approval_id == approval_id for a in pending)
    first = pipe.confirm_and_execute(approval_id)
    second = pipe.confirm_and_execute(approval_id)
    print(
        f"PENDING_RESTART exists={exists} first={first.success} "
        f"second={second.success} buys={_buys(ex)}",
        flush=True,
    )
    return 0


def op_ledger_submit_crash(
    db: str,
    data_dir: str,
    intent_id: str,
    venue_file: str,
    with_venue: str,
) -> int:
    """Window B: approval claimed + ledger SUBMITTING + crash before response."""
    pipe, _ex, _repo = build_pipeline(Path(db), Path(data_dir))
    intent_obj = build_intent(intent_id)
    proposal = pipe.propose(intent_obj)
    approval = pipe.approval_manager.confirm(proposal.approval.approval_id)
    if approval is None or not pipe.submission_ledger.claim(intent_obj):
        print("LEDGER_CLAIM_LOST", flush=True)
        os._exit(1)
    pipe.submission_ledger.mark_submitting(intent_id)
    # OMS lifecycle row is persisted before the venue call (soak oms_lifecycle_v0
    # behavior); it survives the crash and lets recovery resolve the symbol.
    _repo.save_order_status(
        order_id=f"oms-{intent_id}-entry",
        symbol="BTC/USDT",
        status="accepted",
        client_order_id=f"{intent_id}_entry",
    )
    if with_venue == "1":
        Path(venue_file).write_text(
            json.dumps(
                [
                    {
                        "id": f"ex-{intent_id}",
                        "symbol": "BTC/USDT",
                        "side": "buy",
                        "client_order_id": f"{intent_id}_entry",
                        "status": "open",
                        "amount": 0.001,
                    }
                ]
            ),
            encoding="utf-8",
        )
    print(f"LEDGER_SUBMITTING {proposal.approval.approval_id}", flush=True)
    os._exit(1)


def op_ledger_verify_restart(
    db: str, data_dir: str, intent_id: str, approval_id: str
) -> int:
    """Window B restart: approval terminal no-op + ledger single-flight blocks."""
    pipe, ex, _repo = build_pipeline(Path(db), Path(data_dir))
    approval_result = pipe.confirm_and_execute(approval_id)
    intent_obj = build_intent(intent_id)
    prop = pipe.propose(intent_obj)
    route = pipe.confirm_and_execute(prop.approval.approval_id)
    print(
        f"LEDGER_VERIFY approval={approval_result.success} "
        f"single_flight={'SINGLE_FLIGHT' in (route.message or '')} "
        f"buys={_buys(ex)}",
        flush=True,
    )
    return 0


def op_ledger_reconcile(db: str, data_dir: str, venue_file: str) -> int:
    """Window B recovery: reconcile in-flight ledger entries against venue."""
    pipe, _ex, repo = build_pipeline(Path(db), Path(data_dir))
    venue = FileVenueExchange(
        Path(venue_file),
        balance=Decimal("300"),
        prices={"BTC/USDT": Decimal("100")},
    )
    # Post-crash reconciliation runs in a fresh process (the crashed submit
    # died with its process), so the F-1 age-gate is disabled — identical to
    # the startup-recovery semantics in run_trading_startup_recovery.
    service = LedgerRecoveryService(
        pipe.submission_ledger,
        venue,
        repo,
        min_submitting_age_sec=0,
    )
    results = service.reconcile_all()
    print(
        json.dumps([r.to_dict() for r in results], ensure_ascii=False),
        flush=True,
    )
    return 0


def op_ledger_retry(db: str, data_dir: str, intent_id: str) -> int:
    """After FAILED resolution, a retry claim succeeds exactly once."""
    pipe, _ex, _repo = build_pipeline(Path(db), Path(data_dir))
    claimed = pipe.submission_ledger.claim(build_intent(intent_id))
    print(f"RETRY_CLAIM {claimed}", flush=True)
    return 0


def op_fill_write(db: str, fill_id: str) -> int:
    """Window C: persist a fill then hard-crash."""
    repo = Repository(Path(db))
    first = repo.record_fill(
        fill_id=fill_id,
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.001"),
        price=Decimal("100"),
        intent_type="open_long",
        immutable=True,
    )
    print(f"FILL_WRITE first={first}", flush=True)
    os._exit(1)


def op_fill_duplicate(db: str, fill_id: str) -> int:
    """Window C restart: same fill_id is an idempotent no-op."""
    repo = Repository(Path(db))
    first = repo.record_fill(
        fill_id=fill_id,
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.001"),
        price=Decimal("100"),
        intent_type="open_long",
        immutable=True,
    )
    second = repo.record_fill(
        fill_id=fill_id,
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.001"),
        price=Decimal("100"),
        intent_type="open_long",
        immutable=True,
    )
    count = len(repo.list_fills())
    print(f"FILL_DUP first={first} second={second} count={count}", flush=True)
    return 0


def op_event_write(db: str, event_id: str, approval_id: str) -> int:
    """Window D: persist approval event then hard-crash."""
    repo = Repository(Path(db))
    first = repo.record_approval_event(event_id, approval_id, "confirm")
    print(f"EVENT_WRITE first={first}", flush=True)
    os._exit(1)


def op_event_replay(db: str, event_id: str, approval_id: str) -> int:
    """Window D restart: same event is idempotent."""
    repo = Repository(Path(db))
    first = repo.record_approval_event(event_id, approval_id, "confirm")
    second = repo.record_approval_event(event_id, approval_id, "confirm")
    print(f"EVENT_REPLAY first={first} second={second}", flush=True)
    return 0


_OPS = {
    "approval-crash": op_approval_crash,
    "approval-restart": op_approval_restart,
    "pending-crash": op_pending_crash,
    "pending-restart": op_pending_restart,
    "ledger-submit-crash": op_ledger_submit_crash,
    "ledger-verify-restart": op_ledger_verify_restart,
    "ledger-reconcile": op_ledger_reconcile,
    "ledger-retry": op_ledger_retry,
    "fill-write": op_fill_write,
    "fill-duplicate": op_fill_duplicate,
    "event-write": op_event_write,
    "event-replay": op_event_replay,
}


def main() -> int:
    op = sys.argv[1]
    args = sys.argv[2:]
    return int(_OPS[op](*args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())

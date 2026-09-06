"""`python -m sigforge.cli.research_advisory` — advisory review + paper exec.

Gate semantics:
  approve --proposal-id --approver <id>  = Research Advisory Human Gate
  exec    --proposal-id --mode paper     = send approved advisory into the
                                            existing ExecutionPipeline.propose
                                            (never re-approves)
  confirm --approval-id --mode paper     = Execution HITL Gate
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

from sigforge.application.strategy_engine.contract import ExitPlan
from sigforge.contracts.research_signal_proposal import ResearchSignalProposal
from sigforge.research_advisory.bridge import (
    ResearchAdvisoryBridge,
    guard_research_advisory_intent,
)
from sigforge.research_advisory.eligibility import (
    is_advisory_eligible,
    load_advisory_defaults,
)
from sigforge.research_advisory.proposal_store import AdvisoryProposalStore


def _store() -> AdvisoryProposalStore:
    data_dir = Path(os.environ.get("SIGFORGE_DATA_DIR", "data"))
    return AdvisoryProposalStore(
        data_dir / "research_advisory" / "proposals.jsonl"
    )


def _load_proposal(store: AdvisoryProposalStore, proposal_id: str):
    created = store.get(proposal_id)
    if created is None or "proposal" not in created:
        return None
    return ResearchSignalProposal.model_validate(created["proposal"])


def _default_exit_plan() -> ExitPlan:
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.05"),
    )


def _paper_app():
    """Paper ExecutionPipeline (mirrors tests/test_research_advisory_paper_e2e.py)."""
    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
        TradingMode,
    )
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository

    data_dir = Path(os.environ.get("SIGFORGE_DATA_DIR", "data"))
    settings = load_sigforge_settings("config/pilot")
    exchange = FakeExchange(
        balance=Decimal("200"),
        prices={"BTCUSDT": Decimal("100000")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(data_dir / "sigforge.db")
    limits = RiskLimits(
        max_position_pct=Decimal("0.10"),
        max_risk_per_trade_pct=Decimal("0.02"),
        max_daily_loss_pct=Decimal("0.03"),
        max_open_positions=1,
        approval_timeout_sec=600,
        price_drift_pct=Decimal("0.005"),
        max_leverage=1,
        liquidation_buffer_pct=Decimal("0.2"),
    )
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        limits,
        audit_dir=data_dir / "audit",
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=data_dir,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        capital_thin_limits_v0=bool(settings.execution.capital_thin_limits_v0),
        capital_thin_limits=getattr(settings, "capital_thin_limits", None),
        trading_context=TradingContext(
            mode=TradingMode.PAPER,
            venue="fake",
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile="advisory",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=Decimal("100"), max_usdt=Decimal("200")
            ),
            allow_real_order=False,
        ),
    )
    return pipeline, exchange


def _approve(store: AdvisoryProposalStore, proposal_id: str, approver: str) -> int:
    proposal = _load_proposal(store, proposal_id)
    if proposal is None:
        print(f"FAIL: proposal missing: {proposal_id}")
        return 3
    try:
        rec = store.approve(proposal, approver=approver)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 3
    print(json.dumps(rec, sort_keys=True))
    return 0


def _reject(store: AdvisoryProposalStore, proposal_id: str, approver: str) -> int:
    try:
        rec = store.reject(proposal_id, approver=approver)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 3
    print(json.dumps(rec, sort_keys=True))
    return 0


def _exec_paper(
    store: AdvisoryProposalStore, bridge: ResearchAdvisoryBridge, proposal_id: str
) -> int:
    approval = store.approval_for(proposal_id)
    proposal = _load_proposal(store, proposal_id)
    if approval is None or proposal is None:
        print("FAIL: proposal not approved or missing")
        return 5
    pipeline, exchange = _paper_app()
    reference_price = exchange.fetch_ticker_price(proposal.symbol)
    intent = bridge.build_intent(
        proposal,
        approval,
        equity_usdt=Decimal("200"),
        exit_plan=_default_exit_plan(),
        reference_price=reference_price,
    )
    if intent is None:
        print("FAIL: advisory bridge rejected proposal (eligibility/fingerprint/expiry)")
        return 5
    reasons = guard_research_advisory_intent(intent, approval)
    if reasons:
        print("FAIL: advisory intent guard: " + "; ".join(reasons))
        return 6
    result = pipeline.propose(intent)
    if not result.approved or result.approval is None:
        print("FAIL: pipeline proposal rejected")
        return 7
    print(json.dumps({"approval_id": result.approval.approval_id}, sort_keys=True))
    return 0


def _confirm_paper(approval_id: str) -> int:
    pipeline, _ = _paper_app()
    order = pipeline.confirm_and_execute(approval_id)
    print(json.dumps(order.model_dump(mode="json"), sort_keys=True))
    return 0 if order.success else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sig-forge research-advisory")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("--proposal-id", required=True)
    propose = sub.add_parser("propose")
    propose.add_argument("--artifact", required=True)
    approve = sub.add_parser("approve")
    approve.add_argument("--proposal-id", required=True)
    approve.add_argument("--approver", required=True)
    reject = sub.add_parser("reject")
    reject.add_argument("--proposal-id", required=True)
    reject.add_argument("--approver", required=True)
    exec_p = sub.add_parser("exec")
    exec_p.add_argument("--proposal-id", required=True)
    exec_p.add_argument("--mode", default="paper")
    confirm = sub.add_parser("confirm")
    confirm.add_argument("--approval-id", required=True)
    confirm.add_argument("--mode", default="paper")
    args = parser.parse_args(argv)

    store = _store()
    bridge = ResearchAdvisoryBridge(load_advisory_defaults())

    if args.command == "list":
        for line in store.list():
            print(json.dumps(line, sort_keys=True))
        return 0
    if args.command == "show":
        rec = store.get(args.proposal_id)
        if rec is None:
            print(f"FAIL: proposal missing: {args.proposal_id}")
            return 1
        print(json.dumps(rec, sort_keys=True))
        return 0
    if args.command == "propose":
        if not is_advisory_eligible(args.artifact):
            print("FAIL: advisory source set is EMPTY; artifact not eligible")
            return 4
        return 0
    if args.command == "approve":
        return _approve(store, args.proposal_id, args.approver)
    if args.command == "reject":
        return _reject(store, args.proposal_id, args.approver)
    if args.command == "exec":
        if args.mode != "paper":
            print("FAIL: only paper mode is enabled in Phase-1")
            return 8
        return _exec_paper(store, bridge, args.proposal_id)
    if args.command == "confirm":
        if args.mode != "paper":
            print("FAIL: only paper mode is enabled in Phase-1")
            return 8
        return _confirm_paper(args.approval_id)
    return 2


if __name__ == "__main__":
    sys.exit(main())

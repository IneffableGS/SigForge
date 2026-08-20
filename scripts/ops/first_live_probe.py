#!/usr/bin/env python3
"""First-Live Execution Probe (one-shot, human-approved, <=200 USDT).

This is a SEPARATE governance state from NORMAL_CANDIDATE_PRODUCTION. It does
not create candidate authorization, does not certify anything, and does not
persist a reusable live authorization. Its only purpose is to verify the real
MAINNET execution spine once:

    human approve -> mainnet recovery/preflight -> Risk -> Safety -> HITL
    -> one OPEN -> ack -> fill -> OMS -> Truth -> reconciliation
    -> reduce-only CLOSE -> flat.

Phases:
    propose  -> build live app, venue readiness, startup truth, Risk/Safety
                propose -> PendingApproval. Prints approval_id and STOPS.
    execute  -> requires --approval-id and --approve APPROVE_LIVE_ORDER.
                Confirms the single pending approval, verifies ack/fill,
                reduce-only closes, verifies flat.

Never auto_confirm, never force_open, never loops, never submits without the
explicit human token. Any uncertainty fails closed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

LIVE_CONFIG_DIR = "config/small_live"
LIVE_DATA_DIR = "data/small_live"
APPROVE_TOKEN = "APPROVE_LIVE_ORDER"


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["propose", "execute"])
    p.add_argument("--symbol", default="SOL/USDT")
    p.add_argument("--approval-id", default="")
    p.add_argument("--approve", default="", help="explicit human token")
    p.add_argument("--json", action="store_true")
    return p.parse_args()


def _bootstrap() -> None:
    from sigforge.core.config.bootstrap import bootstrap_env

    bootstrap_env(env_file=ROOT / ".env")


def build_live_app():
    from sigforge.application.factory import build_live_app as _build

    return _build(
        config_dir=LIVE_CONFIG_DIR,
        data_dir=LIVE_DATA_DIR,
        confirm_live=True,
    )


async def _live_startup(app) -> dict:
    from sigforge.application.trading_runtime import (
        ensure_live_startup_truth_and_risk,
        ensure_live_venue_readiness,
        run_trading_startup_recovery,
    )

    venue = await ensure_live_venue_readiness(app)
    await ensure_live_startup_truth_and_risk(app)
    recovery = run_trading_startup_recovery(app)
    return {
        "venue_ready": bool((venue or {}).get("ready", False) if isinstance(venue, dict) else True),
        "hedge_mode": bool(app.pipeline.exchange.hedge_mode),
        "recovery_phase": recovery.get("phase"),
        "truth_verified": bool(recovery.get("truth_verified")),
    }


def _open_intent(symbol: str):
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    return TradeIntent(
        intent_id=f"first-live-{uuid4().hex[:12]}",
        symbol=symbol,
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.08")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.03"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=30),
        agent_votes={},
        dissent=[],
        thesis_summary="first-live-execution-probe",
    )


def _close_intent(symbol: str):
    from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent

    return TradeIntent(
        intent_id=f"first-live-close-{uuid4().hex[:12]}",
        symbol=symbol,
        intent_type=IntentType.CLOSE,
        confidence=0.7,
        entry=None,
        exit=ExitSpec(stop_loss_pct=Decimal("0.03"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=30),
        agent_votes={},
        dissent=[],
        thesis_summary="first-live-probe-cleanup",
    )


def _read_position(app, symbol: str) -> Decimal:
    return Decimal(str(app.pipeline.exchange.fetch_position_size(symbol)))


def _flat_state(app, symbol: str) -> dict:
    venue = _read_position(app, symbol)
    open_orders = app.pipeline.exchange.fetch_open_orders(symbol)
    local = app.repository.get_open_position_for_symbol(symbol)
    local_size = Decimal("0") if local is None else (
        abs(local.size) if str(local.side).lower() == "long" else -abs(local.size)
    )
    return {
        "venue_position": str(venue),
        "open_orders": len(open_orders or []),
        "oms_position": str(local_size),
        "flat": venue == 0 and not (open_orders or []) and local is None,
    }


def propose(args: argparse.Namespace) -> int:
    _bootstrap()
    app = build_live_app()
    startup = asyncio.run(_live_startup(app))
    if startup["recovery_phase"] != "ready" or not startup["truth_verified"]:
        print("FAIL: live startup not ready", file=sys.stderr)
        print(json.dumps(startup, default=str))
        return 1

    intent = _open_intent(args.symbol)
    proposal = app.pipeline.propose(intent, trace_id=intent.intent_id)
    if proposal.approval is None:
        print(f"FAIL: no pending approval: {proposal.message}", file=sys.stderr)
        return 1

    payload = {
        "state": "WAITING_FOR_HUMAN_LIVE_ORDER_APPROVAL",
        "approval_id": proposal.approval.approval_id,
        "symbol": args.symbol,
        "intent_id": intent.intent_id,
        "intent_type": intent.intent_type.value,
        "risk_passed": bool(proposal.risk_passed),
        "hedge_mode": startup["hedge_mode"],
        "recovery_phase": startup["recovery_phase"],
        "truth_verified": startup["truth_verified"],
        "flat_before": _flat_state(app, args.symbol),
        "next": (
            f"python scripts/ops/first_live_probe.py execute "
            f"--symbol {args.symbol} --approval-id {proposal.approval.approval_id} "
            f"--approve {APPROVE_TOKEN}"
        ),
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, default=str, indent=2))
    else:
        for k, v in payload.items():
            print(f"{k}={json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, dict) else v}")
    return 0


async def _execute(app, args: argparse.Namespace) -> int:
    if args.approve != APPROVE_TOKEN:
        print("FAIL: explicit human approval token required (--approve APPROVE_LIVE_ORDER)", file=sys.stderr)
        return 1

    startup = await _live_startup(app)
    if startup["recovery_phase"] != "ready" or not startup["truth_verified"]:
        print("FAIL: live startup not ready", file=sys.stderr)
        return 1

    before = _flat_state(app, args.symbol)
    if not before["flat"]:
        print(f"FAIL: baseline not flat: {before}", file=sys.stderr)
        return 1

    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    order = await confirm_and_ensure_outcome(app, args.approval_id)
    if not order.success:
        print(f"FAIL: order not successful: {order.message}", file=sys.stderr)
        return 1

    venue_after_open = _read_position(app, args.symbol)

    close = _close_intent(args.symbol)
    proposal = app.pipeline.propose(close, trace_id=close.intent_id)
    if proposal.approval is not None:
        close_result = await confirm_and_ensure_outcome(app, proposal.approval.approval_id)
    else:
        close_result = proposal.auto_result

    final = _flat_state(app, args.symbol)
    payload = {
        "state": "FIRST_LIVE_EXECUTION_PROBE_COMPLETE" if final["flat"] else "FIRST_LIVE_EXECUTION_PROBE_UNCLEAN",
        "approval_id": args.approval_id,
        "symbol": args.symbol,
        "order_success": bool(order.success),
        "order_id": order.order_id,
        "client_order_id": order.client_order_id,
        "exchange_order_id": order.exchange_order_id,
        "fill_price": str(order.fill_price),
        "amount": str(order.amount),
        "venue_position_after_open": str(venue_after_open),
        "close_success": bool(close_result and getattr(close_result, "success", False)),
        "final": final,
        "flat": final["flat"],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, default=str, indent=2))
    else:
        for k, v in payload.items():
            print(f"{k}={json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, dict) else v}")
    return 0 if final["flat"] else 1


def execute(args: argparse.Namespace) -> int:
    if not args.approval_id:
        print("FAIL: --approval-id required", file=sys.stderr)
        return 1
    _bootstrap()
    app = build_live_app()
    return asyncio.run(_execute(app, args))


def main() -> int:
    args = _parse_args()
    if args.action == "propose":
        return propose(args)
    return execute(args)


if __name__ == "__main__":
    raise SystemExit(main())

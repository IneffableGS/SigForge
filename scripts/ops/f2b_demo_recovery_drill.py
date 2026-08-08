#!/usr/bin/env python3
"""WP-08F F-2B: real Demo UNKNOWN recovery + restart recovery drill.

Validates on the real Demo venue:
  single open limit order
  -> controlled UNKNOWN ledger entry (simulated outcome loss)
  -> LedgerRecoveryService.reconcile against real venue query
  -> recovered to SUBMITTED, NO duplicate order, NO blind retry
  -> cancel cleanup -> flat
  -> restart startup recovery -> READY

Partial fill is exercised at the unit/FileVenue layer (BLOCKED BY VENUE for a
reliable real-venue reproduction is not forced). No retry, no duplicate
submission, no second real order.

Stages:
  A. Configuration Gate      -- DEMO only, consistency validation
  B. Connectivity Gate       -- read-only authenticated connectivity
  C. Market Metadata Gate    -- symbol / precision / limits / ticker
  D. Order Construction      -- minimal legal LIMIT order (non-fill price)
  E. Dry-run Preview         -- auditable plan, NO order (default)
  F. [REAL] limit create     -- single order, stable client_order_id
  G. [REAL] controlled UNKNOWN -- ledger row marked UNKNOWN (outcome lost)
  H. [REAL] reconcile        -- real venue query -> SUBMITTED, no duplicate
  I. [REAL] cancel cleanup   -- cancel open order -> flat
  J. [REAL] restart recovery -- startup recovery on real venue -> READY
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="BTC/USDT", help="OMS-style symbol")
    parser.add_argument("--side", choices=["buy", "sell"], default="buy")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview only; never submits an order (default)",
    )
    parser.add_argument(
        "--real",
        action="store_true",
        default=False,
        help="REAL Demo recovery lifecycle (requires --confirm)",
    )
    parser.add_argument("--confirm", default="", help="Explicit HITL confirmation")
    return parser.parse_args(argv)


def _demo_context():
    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        BinanceEnvironmentProfile,
        resolve_binance_environment,
        validate_environment_consistency,
    )
    from sigforge.core.exchange.ccxt_factory import (
        create_binance_futures_testnet_exchange,
    )
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    environment = resolve_binance_environment("demo")
    if environment is not BinanceEnvironment.DEMO:
        raise RuntimeError("F-2B requires DEMO environment (fail-closed)")
    profile = BinanceEnvironmentProfile.for_environment(environment)
    creds = BinanceCredentialProvider().get_credentials(environment)
    validate_environment_consistency(
        environment,
        endpoint=profile.endpoint,
        credential_source=creds.source,
    )
    exchange = create_binance_futures_testnet_exchange(
        api_key=creds.api_key,
        api_secret=creds.api_secret,
        environment=environment,
    )
    return {
        "environment": environment,
        "profile": profile,
        "creds": creds,
        "exchange": exchange,
    }


def _resolve_ccxt_symbol(exchange, requested: str) -> str:
    markets = exchange.load_markets()
    for cand in (requested, f"{requested}:USDT"):
        if cand in markets:
            return cand
    for sym, market in markets.items():
        if str(market.get("id", "")).replace("/", "") == requested.replace("/", ""):
            return sym
    raise RuntimeError(f"symbol {requested!r} not found in loaded markets")


def build_limit_order_plan(exchange, symbol: str, last_price: Decimal, side: str) -> dict:
    market = exchange.market(symbol)
    limits = market.get("limits") or {}
    amount_limits = limits.get("amount") or {}
    cost_limits = limits.get("cost") or {}
    precision = market.get("precision") or {}
    min_amount = Decimal(str(amount_limits.get("min") or "0"))
    max_amount = Decimal(str(amount_limits.get("max") or "0"))
    min_cost = Decimal(str(cost_limits.get("min") or "0"))
    amount_step = Decimal(str(precision.get("amount") or "0.00000001"))
    if amount_step <= 0:
        amount_step = Decimal("0.00000001")

    limit_price = (
        (last_price * Decimal("0.90")).quantize(Decimal("0.1"))
        if side == "buy"
        else (last_price * Decimal("1.10")).quantize(Decimal("0.1"))
    )
    floor = min_amount
    if min_cost > 0:
        floor = max(floor, min_cost / limit_price)
    if floor <= 0:
        raise RuntimeError("venue metadata does not provide a valid minimum amount")
    if max_amount > 0 and floor > max_amount:
        raise RuntimeError(f"minimum amount {floor} exceeds venue maximum {max_amount}")
    steps = int((floor / amount_step).to_integral_value(rounding="ROUND_CEILING"))
    amount = (Decimal(steps) * amount_step).quantize(amount_step)
    if amount < floor:
        amount = (Decimal(steps + 1) * amount_step).quantize(amount_step)
    if amount <= 0 or amount < min_amount:
        raise RuntimeError("normalized amount below venue minimum (fail-closed)")
    return {
        "symbol": symbol,
        "side": side,
        "order_type": "limit",
        "limit_price": limit_price,
        "amount": amount,
        "min_amount": min_amount,
        "min_cost": min_cost,
        "estimated_notional": amount * limit_price,
    }


def _print_dry_run(ctx: dict, plan: dict, creds) -> None:
    print("environment=demo")
    print(f"endpoint={ctx['profile'].endpoint}")
    print(f"credential_source={creds.source}")
    print(f"credential_fingerprint={creds.fingerprint}")
    print("")
    print(f"symbol={plan['symbol']}")
    print(f"side={plan['side']}")
    print(f"order_type={plan['order_type']}")
    print(f"limit_price={plan['limit_price']}")
    print(f"requested_amount={plan['amount']}")
    print(f"min_amount={plan['min_amount']}")
    print(f"min_notional={plan['min_cost']}")
    print(f"estimated_notional={plan['estimated_notional']}")
    print("")
    print("DRY_RUN=true")
    print("NO ORDER SUBMITTED")


def _real_recovery_lifecycle(ctx: dict, args: argparse.Namespace, plan: dict, creds) -> int:
    if not args.confirm:
        print("FAIL: --confirm required for real Demo recovery lifecycle (HITL)")
        return 1

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
    from sigforge.layer5_execution.exchange.binance import (
        BinanceExchange,
        stable_client_order_id,
    )
    from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService
    from sigforge.layer5_execution.submission.ledger import (
        IntentSubmissionLedger,
        SubmissionState,
    )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    intent = TradeIntent(
        intent_id=f"f2b-{stamp}",
        symbol=plan["symbol"],
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(type="limit", size_pct_equity=Decimal("0.01")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f2b",
    )
    # The ledger's default symbol/client_order_id resolution uses
    # "<intent_id>_entry"; the real order must use the SAME stable cid so the
    # venue query finds it during reconciliation.
    cid = stable_client_order_id(f"{intent.intent_id}_entry")
    print(f"client_order_id={cid}")

    adapter = BinanceExchange(
        client=ctx["exchange"],
        market_type="future",
        adapter_idempotency_v0=True,
    )

    # F. Single real limit order (no retry).
    created = adapter.create_entry_order(
        plan["symbol"],
        plan["side"],
        "limit",
        plan["amount"],
        price=plan["limit_price"],
        client_order_id=cid,
    )
    order_id = str(created.get("id"))
    print(f"created={json.dumps({'id': order_id, 'status': created.get('status')})}")
    if not order_id:
        print("FAIL: no exchange order id returned")
        return 1

    # G. Controlled UNKNOWN: drill-local ledger DB (unique path, no cleanup race
    # on Windows), intent outcome marked UNKNOWN (simulated outcome loss).
    ledger_path = ROOT / "data" / "soak_testnet_v2" / f"f2b_drill_ledger_{stamp}.db"
    ledger = IntentSubmissionLedger(ledger_path)
    ledger.claim(intent)
    ledger.mark_submitting(intent.intent_id)
    ledger.mark_unknown(intent.intent_id, reason="simulated outcome loss")
    entry = ledger.get(intent.intent_id)
    print(f"ledger_before_reconcile={entry.state.value}")
    assert entry.state == SubmissionState.UNKNOWN

    # H. Reconcile against the REAL venue (query by client_order_id).
    service = LedgerRecoveryService(ledger, adapter)
    result = service.reconcile(intent.intent_id, symbol=plan["symbol"])
    print(
        "reconcile="
        + json.dumps(
            {
                "previous": result.previous_state,
                "resolved": result.resolved_state,
                "evidence": result.evidence,
            }
        )
    )
    recovered = ledger.get(intent.intent_id)
    print(f"ledger_after_reconcile={recovered.state.value}")
    if recovered.state != SubmissionState.SUBMITTED:
        print("FAIL: ledger not recovered to SUBMITTED")
        return 1
    # No blind retry: once reconciled as executed, claim is refused.
    if ledger.claim(intent):
        print("FAIL: blind retry allowed after executed reconciliation")
        return 1

    # Venue must still show exactly one order (no duplicate).
    open_orders = adapter.fetch_open_orders(plan["symbol"])
    ids = {str(o.get("id")) for o in (open_orders or [])}
    print(f"open_orders={len(open_orders or [])} contains_ours={order_id in ids}")
    if len(open_orders or []) != 1 or order_id not in ids:
        print("FAIL: duplicate or missing venue order after recovery")
        return 1

    # I. Cancel cleanup -> flat.
    cancelled = adapter.cancel_order(order_id, plan["symbol"])
    print(f"cancel={json.dumps({'id': cancelled.get('id'), 'status': cancelled.get('status')})}")
    remaining = adapter.fetch_open_orders(plan["symbol"])
    pos = adapter.fetch_position_size(plan["symbol"])
    print(f"final_open_orders={len(remaining or [])} position={pos}")
    if (remaining or []) or pos != 0:
        print("FAIL: residual open orders or position after cancel")
        return 1

    # J. Restart startup recovery on the real venue -> READY.
    # Uses an isolated data dir (simulated fresh process restart). The shared
    # data/soak_testnet dir intentionally stays untouched: it carries prior F-1
    # historical fills, and PositionSync correctly reports MISMATCH there
    # (OMS-projected vs flat venue) -> BLOCKED, which is fail-closed behavior.
    from sigforge.application.factory import build_app
    from sigforge.application.trading_runtime import run_trading_startup_recovery

    restart_data_dir = ROOT / "data" / "soak_testnet_v2" / f"f2b_restart_{stamp}"
    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=str(restart_data_dir),
        with_execution=True,
        environment=ctx["environment"],
        confirm_live=False,
    )
    recovery = run_trading_startup_recovery(sf)
    print(f"restart_recovery_phase={recovery['phase']} reason={recovery.get('reason')}")
    if recovery["phase"] != "ready":
        print("FAIL: restart startup recovery not READY")
        return 1

    print("F2B_RECOVERY=PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        ctx = _demo_context()
        creds = ctx["creds"]
        balance = ctx["exchange"].fetch_balance()
        free = balance.get("free", {})
        print(f"connectivity=ok account_usdt={free.get('USDT')}")

        symbol = _resolve_ccxt_symbol(ctx["exchange"], args.symbol)
        ticker = ctx["exchange"].fetch_ticker(symbol)
        last_price = Decimal(str(ticker.get("last") or "0"))
        plan = build_limit_order_plan(ctx["exchange"], symbol, last_price, args.side)

        if args.real:
            if not args.confirm:
                print("FAIL: --confirm required (HITL)")
                return 1
            return _real_recovery_lifecycle(ctx, args, plan, creds)
        _print_dry_run(ctx, plan, creds)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL (fail-closed): {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

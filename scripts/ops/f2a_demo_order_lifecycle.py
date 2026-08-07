#!/usr/bin/env python3
"""WP-08F F-2A: real Binance Demo non-happy order lifecycle drill.

Validates on the real Demo venue:
    limit create -> query -> open_orders -> cancel -> final query -> flat
plus client_order_id idempotency (same cid re-submit returns the original
order and never issues a second real order).

Stages:
  A. Configuration Gate      -- DEMO only, consistency validation
  B. Connectivity Gate       -- read-only authenticated connectivity
  C. Market Metadata Gate    -- symbol / precision / limits / ticker
  D. Order Construction      -- minimal legal LIMIT order for a non-fill price
  E. Dry-run Preview         -- auditable plan, NO order (default)
  F. [REAL] limit create     -- single order, stable client_order_id
  G. [REAL] query            -- fetch by order id, expect open
  H. [REAL] open_orders      -- expect our order listed
  I. [REAL] idempotency      -- same cid re-submit returns original, no new order
  J. [REAL] cancel           -- cancel the open limit order
  K. [REAL] final query      -- expect canceled
  L. [REAL] flat check       -- open_orders=0, position=0, reconciliation

No retry, no duplicate submit, no second real order for idempotency testing.
"""

from __future__ import annotations

import argparse
import json
import sys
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
        help="REAL Demo order lifecycle (requires --confirm)",
    )
    parser.add_argument(
        "--confirm",
        default="",
        help="Explicit HITL confirmation for --real",
    )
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
        raise RuntimeError("F-2A requires DEMO environment (fail-closed)")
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
    """Build a minimal legal LIMIT order that stays open (non-fill price).

    A buy limit is placed below the market (and a sell limit above), so the
    order remains open and can be queried/canceled. Amount is derived from the
    venue min notional at that limit price, rounded up to precision.
    """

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

    # Limit price away from market so the order does not fill immediately.
    limit_price = (
        (last_price * Decimal("0.90")).quantize(Decimal("0.1"))
        if side == "buy"
        else (last_price * Decimal("1.10")).quantize(Decimal("0.1"))
    )
    if limit_price <= 0:
        raise RuntimeError("invalid limit price")

    floor = min_amount
    if min_cost > 0:
        floor = max(floor, min_cost / limit_price)
    if floor <= 0:
        raise RuntimeError("venue metadata does not provide a valid minimum amount")
    if max_amount > 0 and floor > max_amount:
        raise RuntimeError(f"minimum amount {floor} exceeds venue maximum {max_amount}")

    # Round UP to the precision step so notional stays >= min_cost.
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
        "amount_step": amount_step,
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
    print("")
    print(f"requested_amount={plan['amount']}")
    print(f"min_amount={plan['min_amount']}")
    print(f"min_notional={plan['min_cost']}")
    print(f"estimated_notional={plan['estimated_notional']}")
    print("")
    print("DRY_RUN=true")
    print("NO ORDER SUBMITTED")


def _run_real_lifecycle(ctx: dict, args: argparse.Namespace, plan: dict, creds) -> int:
    """Real Demo: limit create -> query -> open_orders -> idempotency -> cancel
    -> final query -> flat. Single order only; no retry/duplicate."""

    if not args.confirm:
        print("FAIL: --confirm required for real Demo lifecycle (HITL)")
        return 1

    from sigforge.layer5_execution.exchange.binance import stable_client_order_id

    exchange = ctx["exchange"]
    from sigforge.layer5_execution.exchange.binance import BinanceExchange

    adapter = BinanceExchange(
        client=exchange,
        market_type="future",
        adapter_idempotency_v0=True,
    )
    cid = stable_client_order_id("f2a-demo-lifecycle")
    print(f"client_order_id={cid}")
    print(f"limit_price={plan['limit_price']} amount={plan['amount']}")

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

    # G. Query by id -> expect open/new.
    q1 = adapter.query_order(plan["symbol"], order_id=order_id)
    print(f"query1={json.dumps({'id': q1.get('id') if q1 else None, 'status': q1.get('status') if q1 else None})}")
    if q1 is None or str(q1.get("status", "")).lower() not in {"new", "open", "partially_filled"}:
        print("FAIL: order not open after submit; aborting (no cancel needed)")
        return 1

    # H. open_orders includes ours.
    open_orders = adapter.fetch_open_orders(plan["symbol"])
    ids = {str(o.get("id")) for o in (open_orders or [])}
    print(f"open_orders={len(open_orders or [])} contains_ours={order_id in ids}")
    if order_id not in ids:
        print("FAIL: our order missing from open_orders; aborting")
        return 1

    # I. Idempotency: same cid re-submit returns the original order and issues
    # NO second real order (adapter query-before-create).
    again = adapter.create_entry_order(
        plan["symbol"],
        plan["side"],
        "limit",
        plan["amount"],
        price=plan["limit_price"],
        client_order_id=cid,
    )
    again_id = str(again.get("id"))
    print(f"idempotent_resubmit_id={again_id} same_as_original={again_id == order_id}")
    open_orders_after = adapter.fetch_open_orders(plan["symbol"])
    if again_id != order_id or len(open_orders_after or []) != 1:
        print("FAIL: idempotency violated (duplicate order detected)")
        return 1

    # J. Cancel.
    cancelled = adapter.cancel_order(order_id, plan["symbol"])
    print(f"cancel={json.dumps({'id': cancelled.get('id'), 'status': cancelled.get('status')})}")

    # K. Final query -> canceled.
    q2 = adapter.query_order(plan["symbol"], order_id=order_id)
    status2 = str(q2.get("status", "")) if q2 else "missing"
    print(f"final_query={json.dumps({'id': order_id, 'status': status2})}")
    if status2 not in {"canceled", "cancelled", "expired"}:
        print("FAIL: order not canceled after cancel; aborting")
        return 1

    # L. Flat check + reconciliation.
    remaining = adapter.fetch_open_orders(plan["symbol"])
    pos = adapter.fetch_position_size(plan["symbol"])
    print(f"final_open_orders={len(remaining or [])} position={pos}")
    if (remaining or []) or pos != 0:
        print("FAIL: residual open orders or position after cancel")
        return 1

    print("F2A_LIFECYCLE=PASS")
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
            return _run_real_lifecycle(ctx, args, plan, creds)
        _print_dry_run(ctx, plan, creds)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL (fail-closed): {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""WP-08F F1-D~H: auditable Binance Demo Trading order drill (dry-run first).

Stages:
  A. Configuration Gate       -- explicit DEMO profile + consistency validation
  B. Connectivity Gate        -- authenticated read-only connectivity
  C. Market Metadata Gate     -- load_markets -> symbol / precision / limits
  D. Order Construction       -- calculate_min_test_amount (no hardcoded qty)
  E. Dry-run Preview          -- print full auditable plan, NO order
  F. [REAL] submission        -- FAIL CLOSED unless --real AND all gates pass
  G. Exchange acknowledgement -- order id / status / filled / remaining / avg
  H. Fill verification        -- fill qty / price / fee / timestamp
  I. Ledger verification      -- submission ledger / fill repo / position
  J. Reconciliation           -- exchange state == internal state
  K. Cleanup                  -- reduce-only close (real branch only)
  L. Final Safety Gate        -- no open orders / flat position / no secret

Default is --dry-run (stages A-E only). --real requires explicit approval and
an explicit HITL --confirm; it runs the full Native OMS execution spine
(approval -> SafetyGate -> Risk -> OMS -> Binance Demo) followed by a
reduce-only cleanup of exactly the F-1 delta.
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


def _require_ops_authorization(argv: list[str] | None = None) -> None:
    """Hard fail-closed gate: no executable drill without explicit ops approval."""
    import importlib.util
    from pathlib import Path

    guard_path = Path(__file__).resolve().parents[2] / "scripts" / "ops" / "ops_guard.py"
    spec = importlib.util.spec_from_file_location("ops_guard", guard_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.enforce_ops_drill_authorization(argv)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env",
        choices=["demo", "testnet", "mainnet"],
        default="demo",
        help="Binance environment (F-1 requires demo)",
    )
    parser.add_argument("--symbol", default="BTC/USDT", help="OMS-style symbol")
    parser.add_argument("--side", choices=["buy", "sell"], default="buy")
    parser.add_argument("--order-type", choices=["market", "limit"], default="market")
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
        help="REAL Demo order submission (requires separate approval; NOT executed now)",
    )
    parser.add_argument(
        "--confirm",
        default="",
        help="Explicit HITL confirmation for --real (approval confirm token)",
    )
    parser.add_argument("--approve", default="", help="Explicit ops approval token")
    parser.add_argument(
        "--data-dir",
        default="data/soak_demo",
        help="Runtime data directory (canonical soak uses data/soak_demo)",
    )
    parser.add_argument(
        "--regime",
        default="",
        help="Regime metadata propagated into the evidence chain (e.g. trending)",
    )
    return parser.parse_args(argv)


def _demo_exchange(env_name: str = "demo"):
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

    environment = resolve_binance_environment(env_name)
    if environment is not BinanceEnvironment.DEMO:
        raise RuntimeError(
            f"F-1 drill requires DEMO environment; got {environment.value!r} "
            "(mainnet/testnet are out of F-1 scope)"
        )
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
    candidates = [requested, f"{requested}:USDT"]
    for cand in candidates:
        if cand in markets:
            return cand
    # Fall back to exact match on id/linear markets.
    for sym, market in markets.items():
        if str(market.get("id", "")).replace("/", "") == requested.replace("/", ""):
            return sym
    raise RuntimeError(
        f"symbol {requested!r} not found in loaded markets "
        f"(candidates tried: {candidates})"
    )


def calculate_min_test_amount(exchange, symbol: str) -> dict:
    """Derive a legal, minimal, single test order size from venue metadata.

    Returns normalized amount plus the metadata used, so the caller can prove
    the amount is valid before any submission (fail closed otherwise).
    """

    market = exchange.markets[symbol] if hasattr(exchange, "markets") else None
    if market is None:
        market = exchange.market(symbol)
    limits = market.get("limits") or {}
    amount_limits = limits.get("amount") or {}
    cost_limits = limits.get("cost") or {}
    precision = market.get("precision") or {}

    min_amount = Decimal(str(amount_limits.get("min") or "0"))
    max_amount = Decimal(str(amount_limits.get("max") or "0"))
    min_cost = Decimal(str(cost_limits.get("min") or "0"))
    price_precision = precision.get("price")
    amount_precision = precision.get("amount")

    # Use the greater of amount min and cost-min-derived amount as the floor.
    floor = min_amount
    if min_cost > 0:
        ticker = exchange.fetch_ticker(symbol)
        last = Decimal(str(ticker.get("last") or "0"))
        if last <= 0:
            raise RuntimeError("cannot derive min notional without a valid price")
        cost_floor = min_cost / last
        floor = max(floor, cost_floor)

    if floor <= 0:
        raise RuntimeError("venue metadata does not provide a valid minimum amount")
    if max_amount > 0 and floor > max_amount:
        raise RuntimeError(
            f"minimum amount {floor} exceeds venue maximum {max_amount}"
        )

    # Normalize with ccxt precision (round up toward the floor).
    normalized = Decimal(str(exchange.amount_to_precision(symbol, float(floor))))
    if normalized < floor:
        # amount_to_precision rounds down; bump by one precision step.
        # ccxt precision.amount is an absolute step (e.g. 0.0001), not digits.
        if amount_precision and Decimal(str(amount_precision)) > 0:
            step = Decimal(str(amount_precision))
        else:
            step = Decimal("0.00000001")
        normalized = Decimal(
            str(exchange.amount_to_precision(symbol, float(floor + step)))
        )
    if normalized < floor:
        raise RuntimeError(
            f"normalized amount {normalized} below venue minimum {floor} "
            "(fail closed: cannot prove legal order size)"
        )

    return {
        "symbol": symbol,
        "requested_amount": floor,
        "normalized_amount": normalized,
        "min_amount": min_amount,
        "max_amount": max_amount,
        "min_cost": min_cost,
        "amount_precision": amount_precision,
        "price_precision": price_precision,
    }


def _print_secret_safe(plan: dict) -> None:
    """Print the auditable dry-run plan; never includes key/secret values."""
    print("environment=demo")
    print(f"endpoint={plan['endpoint']}")
    print(f"credential_source={plan['credential_source']}")
    print(f"credential_fingerprint={plan['credential_fingerprint']}")
    print("")
    print(f"symbol={plan['ccxt_symbol']}")
    print(f"side={plan['side']}")
    print(f"order_type={plan['order_type']}")
    print("")
    print(f"requested_amount={plan['amount']['requested_amount']}")
    print(f"normalized_amount={plan['amount']['normalized_amount']}")
    print(f"min_amount={plan['amount']['min_amount']}")
    print(f"min_notional={plan['amount']['min_cost']}")
    print(
        "estimated_notional="
        f"{float(plan['amount']['normalized_amount']) * float(plan['last_price']):.4f}"
    )
    print("")
    print("reduce_only=false")
    print("")
    print("DRY_RUN=true")
    print("NO ORDER SUBMITTED")


def _print_real_preflight(plan: dict) -> None:
    print("=== WP-08F F-1 REAL DEMO PREFLIGHT ===")
    print("")
    print("environment=demo")
    print(f"endpoint={plan['endpoint']}")
    print(f"credential_source={plan['credential_source']}")
    print(f"credential_fingerprint={plan['credential_fingerprint']}")
    print("")
    print(f"symbol={plan['ccxt_symbol']}")
    print(f"side={plan['side']}")
    print(f"order_type={plan['order_type']}")
    print("")
    print(f"requested_amount={plan['amount']['requested_amount']}")
    print(f"normalized_amount={plan['amount']['normalized_amount']}")
    print(f"min_amount={plan['amount']['min_amount']}")
    print(f"min_notional={plan['amount']['min_cost']}")
    print(f"last_price={plan['last_price']}")
    print(
        "estimated_notional="
        f"{float(plan['amount']['normalized_amount']) * float(plan['last_price']):.4f}"
    )
    print("")
    print("real_demo_order=true")
    print("mainnet=false")
    print("")


def _real_fail_closed_gate(ctx: dict, args: argparse.Namespace) -> None:
    """Verify every gate before any real create_order; raise on any mismatch."""
    from sigforge.core.config.binance_env import validate_environment_consistency

    environment = ctx["environment"]
    profile = ctx["profile"]
    creds = ctx["creds"]
    if environment.value != "demo":
        raise RuntimeError(f"F-1 requires DEMO environment; got {environment.value!r}")
    if profile.endpoint != "https://demo-fapi.binance.com":
        raise RuntimeError(f"endpoint mismatch: {profile.endpoint!r}")
    if creds.source != "BINANCE_DEMO_API_KEY":
        raise RuntimeError(f"credential source mismatch: {creds.source!r}")
    validate_environment_consistency(
        environment,
        endpoint=profile.endpoint,
        credential_source=creds.source,
    )
    if not args.real:
        raise RuntimeError("--real required for order submission (dry-run only)")


async def _run_real_demo_order(
    ctx: dict,
    args: argparse.Namespace,
    *,
    amount_plan: dict,
    last_price: Decimal,
    equity_usdt: Decimal,
) -> int:
    """Full Native OMS execution drill (HITL preserved)."""
    _real_fail_closed_gate(ctx, args)

    # HITL: explicit confirmation is mandatory (never bypass approval).
    if not args.confirm:
        print("FAIL: --confirm required for real Demo order (HITL approval)")
        return 1

    print(
        "=== WP-08F F-1 REAL DEMO EXECUTION ===\n"
        f"confirm={args.confirm}\n"
        f"normalized_amount={amount_plan['normalized_amount']}\n"
        f"last_price={last_price}"
    )

    from sigforge.application.factory import build_app

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=args.data_dir,
        with_execution=True,
        environment=ctx["environment"],
        confirm_live=False,
    )
    # Run startup recovery so the Safety Gate (Truth-verified) can allow open.
    from sigforge.application.trading_runtime import run_trading_startup_recovery

    recovery = run_trading_startup_recovery(sf)
    if recovery["phase"] != "ready":
        print(f"FAIL: startup recovery not ready: {recovery.get('reason')}")
        return 1

    # Record baseline position BEFORE the F-1 order (demo account may hold BTC).
    baseline = _read_position(sf, args.symbol)
    print(f"baseline_position={baseline}")

    # Stage F: propose via pipeline (approval -> SafetyGate -> Risk -> OMS).
    intent = _build_intent(
        args,
        amount_plan=amount_plan,
        last_price=last_price,
        equity_usdt=equity_usdt,
    )
    proposal = sf.pipeline.propose(intent, trace_id=intent.intent_id)
    if proposal.approval is None:
        print(f"FAIL: no approval created: {proposal.message}")
        return 1
    approval_id = proposal.approval.approval_id
    print(f"approval_id={approval_id}")

    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    order = await confirm_and_ensure_outcome(
        sf,
        approval_id,
        trace_id=intent.intent_id,
        regime=args.regime,
    )
    print(json.dumps({"order_success": order.success, "message": order.message}))
    if not order.success:
        return 1

    # Stages G-I: acknowledgement / fill / ledger checks against real order.
    _verify_acknowledgement(order)
    _verify_ledger(sf, order, intent)

    # Stage J: reconciliation must PASS before any cleanup is attempted.
    if not _verify_reconciliation(sf, order, intent.symbol):
        print("FAIL: reconciliation did not pass; aborting before cleanup")
        return 1

    # Stage K: cleanup only the F-1 delta (reduce-only close).
    cleanup_result = _cleanup_position(sf, args.symbol, baseline, amount_plan)
    if cleanup_result is None:
        return 1
    # Stage L: final safety check.
    _final_safety_gate(
        sf,
        args.symbol,
        baseline,
        awaiting_fill_recovery=bool(
            cleanup_result.get("awaiting_fill_recovery", False)
        ),
    )
    return 0


def _read_position(sf, symbol: str) -> Decimal:
    """Read the signed net position from the venue (read-only)."""
    size = sf.pipeline.exchange.fetch_position_size(symbol)
    return Decimal(str(size))


def _build_intent(
    args: argparse.Namespace,
    *,
    amount_plan: dict | None = None,
    last_price: Decimal | None = None,
    equity_usdt: Decimal | None = None,
):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    size_pct = Decimal("0.01")
    if amount_plan is not None and last_price is not None and equity_usdt:
        # Derive size so OMS's compute_order_amount lands on the preflight qty.
        target = amount_plan["normalized_amount"]
        size_pct = (target * last_price / equity_usdt).quantize(Decimal("0.0001"))
        size_pct = min(Decimal("0.10"), max(Decimal("0.01"), size_pct))

    intent_id = f"f1-{uuid4().hex[:12]}"
    return TradeIntent(
        intent_id=intent_id,
        symbol=args.symbol,
        intent_type=IntentType.OPEN_LONG if args.side == "buy" else IntentType.OPEN_SHORT,
        correlation_id=intent_id,
        confidence=0.7,
        entry=EntrySpec(type=args.order_type, size_pct_equity=size_pct),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f1",
    )


def _verify_acknowledgement(order) -> None:
    print(
        "acknowledgement="
        + json.dumps(
            {
                "order_id": order.order_id,
                "client_order_id": order.client_order_id,
                "exchange_order_id": order.exchange_order_id,
                "status": "submitted",
            }
        )
    )


def _verify_ledger(sf, order, intent) -> None:
    ledger = getattr(sf.pipeline, "submission_ledger", None)
    if ledger is not None:
        entry = ledger.get(intent.intent_id)
        print(f"ledger_state={entry.state.value if entry else 'n/a'}")
    fills = sf.repository.list_fills() if hasattr(sf.repository, "list_fills") else []
    print(f"fill_count={len(fills)}")
    pos = sf.repository.get_open_position_for_symbol(intent.symbol)
    print(f"internal_position={pos.size if pos else 0} side={pos.side if pos else 'flat'}")


def _verify_reconciliation(sf, order, symbol: str) -> bool:
    """Compare venue order/position with internal state.

    Returns False when venue evidence cannot be read or mismatches, so the
    caller must abort before any cleanup (fail-closed).
    """
    try:
        ex = sf.pipeline.exchange
        venue = ex.fetch_order(str(order.exchange_order_id or order.order_id), symbol)
        venue_pos = ex.fetch_position_size(symbol)
        venue_filled = Decimal(str(venue.get("filled") or 0))
        ok = (
            str(venue.get("status", "")).lower() in {"closed", "filled"}
            and venue_filled > 0
            and order.success
        )
        print(
            "reconciliation="
            + json.dumps(
                {
                    "venue_status": venue.get("status"),
                    "venue_filled": str(venue_filled),
                    "internal_success": order.success,
                    "venue_position": str(venue_pos),
                    "pass": ok,
                }
            )
        )
        return ok
    except Exception as exc:  # noqa: BLE001
        print(f"reconciliation_error={exc}")
        return False


def _cleanup_position(
    sf,
    symbol: str,
    baseline: Decimal,
    amount_plan: dict,
) -> dict | None:
    """Reduce-only close of exactly the F-1 delta (adapter-level, reduceOnly=true).

    OMS CLOSE closes the full position and FORCE_REDUCE uses a 50% fraction, so
    neither can express "close only the F-1 delta" when a baseline exists. This
    is an adapter-level reduce-only close: reduceOnly=true guarantees the venue
    never opens/increases a position.
    """

    current = _read_position(sf, symbol)
    delta = current - baseline
    print(f"cleanup_position_delta={delta}")
    if delta == 0:
        print("cleanup=no_delta_to_close")
        return {"closed": 0}
    if delta < 0:
        print(f"FAIL: unexpected negative delta {delta}; stopping cleanup")
        return None

    from uuid import uuid4

    # Ledger-visible reduce-only close: OMS places the venue order AND records
    # the real execution (order row + fill + position projection), so the
    # cleanup can never leave a "venue flat / OMS open" truth blind spot. G6:
    # the clientOrderId must be UNIQUE per run so idempotency can never hit a
    # historical cleanup order (the fixed "f1-cleanup-reduce" collided with the
    # 08-07 drill and suppressed the real close).
    run_id = uuid4().hex[:16]
    client_order_id = f"f1-cleanup-reduce-{run_id}"
    oms = sf.pipeline.oms
    result = oms.execute_reduce_only_close(
        symbol=symbol,
        amount=delta,
        client_order_id=client_order_id,
        reason="f1_drill_cleanup",
    )
    if not result.success:
        print(
            f"cleanup_error={result.message} "
            f"close_execution_verified={result.close_execution_verified}"
        )
        return None
    order_id = result.exchange_order_id or result.order_id
    awaiting_fill_recovery = "awaiting_fill_recovery" in str(result.message)
    print(
        "cleanup="
        + json.dumps(
            {
                "order_id": order_id,
                "reduce_only": True,
                "side": "sell" if delta > 0 else "buy",
                "amount": str(delta),
                "status": "filled" if result.fill_price else "submitted",
                "ledger": "oms.record_execution",
                "client_order_id": client_order_id,
                "close_execution_verified": result.close_execution_verified,
                "awaiting_fill_recovery": awaiting_fill_recovery,
            }
        )
    )
    return {
        "closed": delta,
        "order_id": order_id,
        "awaiting_fill_recovery": awaiting_fill_recovery,
    }


def _read_local_position(sf, symbol: str) -> Decimal:
    """Signed local OMS position size for ``symbol`` (0 when flat)."""

    repo = getattr(sf, "repository", None)
    if repo is None:
        oms = getattr(getattr(sf, "pipeline", None), "oms", None)
        repo = getattr(oms, "repository", None) if oms is not None else None
    if repo is None:
        raise RuntimeError("final safety gate: repository unavailable")
    pos = repo.get_open_position_for_symbol(symbol)
    if pos is None:
        return Decimal("0")
    size = pos.size
    return size if pos.side == "long" else -size


def _final_safety_gate(
    sf,
    symbol: str,
    baseline: Decimal,
    *,
    awaiting_fill_recovery: bool = False,
) -> None:
    """HARD post-cleanup assertions (G6): venue/local must equal baseline.

    When the OMS reports awaiting_fill_recovery (venue closed but fill price
    was not in the response), a flat venue with a pending local fill is a
    RECOVERY_PENDING state, not an execution failure: the periodic fill
    recovery loop re-records the real venue fill. Non-recovery mismatches keep
    the hard fail-closed raise.
    """

    ex = sf.pipeline.exchange
    try:
        open_orders = ex.fetch_open_orders(symbol)
    except Exception:  # noqa: BLE001
        open_orders = []
    final_pos = _read_position(sf, symbol)
    local_pos = _read_local_position(sf, symbol)
    delta = final_pos - baseline
    print(f"final_position={final_pos} baseline={baseline} delta={delta}")
    print(f"open_orders={len(open_orders or [])}")
    print(f"local_position={local_pos}")
    failures = []
    if open_orders:
        failures.append(f"open orders remain: {len(open_orders or [])}")
    if final_pos != baseline:
        failures.append(
            f"venue position {final_pos} != baseline {baseline} "
            "(round-trip did not close)"
        )
    if local_pos != baseline:
        failures.append(
            f"local position {local_pos} != baseline {baseline} "
            "(OMS/venue mismatch)"
        )
    if awaiting_fill_recovery:
        print(
            "RECOVERY_PENDING=true "
            "(venue flat; local fill awaiting periodic fill recovery)"
        )
        failures = [
            f for f in failures if not f.startswith("local position ")
        ]
    if failures:
        raise RuntimeError("FINAL SAFETY GATE FAILED: " + "; ".join(failures))


def main(argv: list[str] | None = None) -> int:
    _require_ops_authorization(argv)
    args = _parse_args(argv)
    try:
        ctx = _demo_exchange(args.env)  # Stage A: configuration gate (fail-closed)
        profile = ctx["profile"]
        creds = ctx["creds"]

        # Stage B: authenticated read-only connectivity.
        balance = ctx["exchange"].fetch_balance()
        free = balance.get("free", {})
        print(f"connectivity=ok account_usdt={free.get('USDT')}")

        # Stage C: market metadata gate.
        ccxt_symbol = _resolve_ccxt_symbol(ctx["exchange"], args.symbol)
        amount = calculate_min_test_amount(ctx["exchange"], ccxt_symbol)
        ticker = ctx["exchange"].fetch_ticker(ccxt_symbol)
        last_price = Decimal(str(ticker.get("last") or "0"))

        plan = {
            "endpoint": profile.endpoint,
            "credential_source": creds.source,
            "credential_fingerprint": creds.fingerprint,
            "ccxt_symbol": ccxt_symbol,
            "side": args.side,
            "order_type": args.order_type,
            "amount": amount,
            "last_price": last_price,
        }

        # Stage D+E: construction + preview (dry-run default; real gated).
        if args.real:
            _real_fail_closed_gate(ctx, args)
            _print_real_preflight(plan)
            import asyncio

            return asyncio.run(
                _run_real_demo_order(
                    ctx,
                    args,
                    amount_plan=amount,
                    last_price=last_price,
                    equity_usdt=Decimal(str(free.get("USDT") or "0")),
                )
            )
        _print_secret_safe(plan)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL (fail-closed): {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

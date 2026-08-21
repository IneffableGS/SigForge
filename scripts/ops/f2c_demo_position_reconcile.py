#!/usr/bin/env python3
"""WP-08F F-2C: real Demo three-way position reconciliation drill.

Validates on the real Demo venue with an isolated clean data dir:
  baseline (exchange == internal == ledger)
  -> open (market) via full Native OMS pipeline (fill + position persisted)
  -> during (exchange == internal == ledger == delta)
  -> close (reduce-only) via full Native OMS pipeline
  -> after (0 == 0 == 0)

No retry, no duplicate submission, no Mainnet. Any state read failure or
three-way mismatch fails closed (never swallowed as zero, never auto-fixed).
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
        help="REAL Demo position reconciliation (requires --confirm)",
    )
    parser.add_argument("--confirm", default="", help="Explicit HITL confirmation")
    parser.add_argument("--approve", default="", help="Explicit ops approval token")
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
        raise RuntimeError("F-2C requires DEMO environment (fail-closed)")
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


def _signed_position_from_fills(fills: list[dict]) -> Decimal:
    """Net signed position from the fill ledger: buy +, sell -."""
    net = Decimal("0")
    for fill in fills or []:
        side = str(fill.get("side") or "").lower()
        amount = Decimal(str(fill.get("amount") or "0"))
        if side == "sell":
            net -= amount
        else:
            net += amount
    return net


def _three_way(sf, symbol: str, ccxt_symbol: str) -> dict:
    """Read exchange / internal / ledger positions (fail-closed on read errors)."""
    exchange_pos = sf.pipeline.exchange.fetch_position_size(ccxt_symbol)
    internal = sf.repository.get_open_position_for_symbol(symbol)
    internal_pos = Decimal("0")
    if internal is not None:
        size = abs(internal.size)
        internal_pos = -size if str(internal.side).lower() == "short" else size
    ledger_pos = _signed_position_from_fills(
        sf.repository.list_fills_for_symbol(symbol)
    )
    return {
        "exchange": Decimal(str(exchange_pos)),
        "internal": internal_pos,
        "ledger": ledger_pos,
    }


def _reconcile_three_way(state: dict) -> tuple[bool, list[str]]:
    values = [state["exchange"], state["internal"], state["ledger"]]
    reasons: list[str] = []
    if values[0] != values[1]:
        reasons.append(f"exchange != internal: {values[0]} vs {values[1]}")
    if values[1] != values[2]:
        reasons.append(f"internal != ledger: {values[1]} vs {values[2]}")
    return (len(reasons) == 0, reasons)


def _build_intent(intent_id: str, symbol: str, side: str, intent_type: str):
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    return TradeIntent(
        intent_id=intent_id,
        symbol=symbol,
        intent_type=IntentType(intent_type),
        confidence=0.7,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.01"))
        if intent_type in {"open_long", "open_short"}
        else None,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f2c",
    )


def _print_dry_run(ctx: dict, creds, plan: dict) -> None:
    print("environment=demo")
    print(f"endpoint={ctx['profile'].endpoint}")
    print(f"credential_source={creds.source}")
    print(f"credential_fingerprint={creds.fingerprint}")
    print("")
    print(f"symbol={plan['symbol']} ccxt_symbol={plan['ccxt_symbol']}")
    print(f"side={plan['side']} order_type=market")
    print(f"planned_size_pct=0.01")
    print("")
    print("DRY_RUN=true")
    print("NO ORDER SUBMITTED")


def _real_reconcile(ctx: dict, args: argparse.Namespace, plan: dict, creds) -> int:
    if not args.confirm:
        print("FAIL: --confirm required for real Demo reconciliation (HITL)")
        return 1

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    data_dir = ROOT / "data" / "soak_demo" / f"f2c_{stamp}"

    from sigforge.application.factory import build_app
    from sigforge.application.trading_runtime import run_trading_startup_recovery

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir=str(data_dir),
        with_execution=True,
        environment=ctx["environment"],
        confirm_live=False,
    )
    recovery = run_trading_startup_recovery(sf)
    print(f"startup_recovery_phase={recovery['phase']}")
    if recovery["phase"] != "ready":
        print("FAIL: startup recovery not READY")
        return 1

    symbol = plan["symbol"]
    ccxt_symbol = plan["ccxt_symbol"]

    # Baseline: three-way must agree (demo is flat; any mismatch fails closed).
    before = _three_way(sf, symbol, ccxt_symbol)
    ok, reasons = _reconcile_three_way(before)
    print(f"before={json.dumps({k: str(v) for k, v in before.items()})}")
    if not ok:
        print(f"FAIL: baseline three-way mismatch: {reasons}")
        return 1
    if before["exchange"] != 0:
        # Non-zero baseline is out of the automated F-2C scope: do not flatten
        # the account. Requires a dedicated delta-close flow (manual).
        print(f"FAIL: baseline position non-zero ({before['exchange']}); "
              "automated F-2C requires flat baseline (manual delta-close needed)")
        return 1

    # Open via full Native OMS pipeline (HITL approval -> Safety -> Risk -> OMS).
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    open_intent = _build_intent(
        f"f2c-open-{stamp}", symbol, args.side,
        "open_long" if args.side == "buy" else "open_short",
    )
    proposal = sf.pipeline.propose(open_intent)
    if proposal.approval is None:
        print(f"FAIL: no approval created: {proposal.message}")
        return 1
    open_result = await_confirm(sf, proposal.approval.approval_id)
    print(f"open_result={json.dumps({'success': open_result.success, 'message': open_result.message})}")
    if not open_result.success:
        print("FAIL: open order failed")
        return 1

    # During: three-way must equal the delta.
    during = _three_way(sf, symbol, ccxt_symbol)
    ok, reasons = _reconcile_three_way(during)
    print(f"during={json.dumps({k: str(v) for k, v in during.items()})}")
    if not ok:
        print(f"FAIL: during three-way mismatch: {reasons}")
        return 1
    if during["exchange"] == 0:
        print("FAIL: expected non-zero position after open (fill missing)")
        return 1

    # Close via full Native OMS pipeline (reduce-only CLOSE, no new risk).
    close_intent = _build_intent(f"f2c-close-{stamp}", symbol, args.side, "close")
    close_proposal = sf.pipeline.propose(close_intent)
    if close_proposal.approval is not None:
        close_result = await_confirm(sf, close_proposal.approval.approval_id)
    else:
        close_result = close_proposal.auto_result
    print(f"close_result={json.dumps({'success': close_result.success, 'message': close_result.message})}")
    if not close_result.success:
        print("FAIL: close order failed")
        return 1

    # After: three-way must return to zero.
    after = _three_way(sf, symbol, ccxt_symbol)
    ok, reasons = _reconcile_three_way(after)
    print(f"after={json.dumps({k: str(v) for k, v in after.items()})}")
    if not ok:
        print(f"FAIL: after three-way mismatch: {reasons}")
        return 1
    if after["exchange"] != 0:
        print(f"FAIL: position not flat after close: {after['exchange']}")
        return 1

    print("F2C_RECONCILE=PASS")
    return 0


def await_confirm(sf, approval_id):
    """Await the confirm_and_ensure_outcome coroutine (sync wrapper)."""
    import asyncio

    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    return asyncio.run(confirm_and_ensure_outcome(sf, approval_id))


def main(argv: list[str] | None = None) -> int:
    _require_ops_authorization(argv)
    args = _parse_args(argv)
    try:
        ctx = _demo_context()
        creds = ctx["creds"]
        balance = ctx["exchange"].fetch_balance()
        free = balance.get("free", {})
        print(f"connectivity=ok account_usdt={free.get('USDT')}")

        symbol = args.symbol
        ccxt_symbol = _resolve_ccxt_symbol(ctx["exchange"], symbol)
        plan = {"symbol": symbol, "ccxt_symbol": ccxt_symbol, "side": args.side}

        if args.real:
            if not args.confirm:
                print("FAIL: --confirm required (HITL)")
                return 1
            return _real_reconcile(ctx, args, plan, creds)
        _print_dry_run(ctx, creds, plan)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL (fail-closed): {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

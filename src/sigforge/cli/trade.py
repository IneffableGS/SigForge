from __future__ import annotations

import argparse
import asyncio
import json

from sigforge.cli.helpers import (
    analysis_app,
    console_safe,
    mode_from_args,
    parse_symbol_list,
    print_analyze_json,
    print_analyze_result,
    print_trade_result,
    symbol_registry,
    tradeable_snapshot,
)

async def cmd_trade(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.application.trade_service import TradeService

    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
    service = TradeService(app)
    try:
        result = await service.trade(
            args.symbol,
            auto_confirm=args.confirm,
            dry_run=args.dry_run,
            profile=getattr(args, "profile", None) or "live_credible",
        )
    except Exception as exc:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        if isinstance(exc, InsufficientMarketDataError):
            print(f"FAIL: {exc}")
            return 1
        raise
    print_trade_result(result, args.json, mode)
    return 0


def cmd_trade_confirm(args) -> int:
    from sigforge.application.factory import build_app

    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    try:
        order = app.pipeline.confirm_and_execute(args.approval_id)
    except (KeyError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    if args.json:
        import json

        print(json.dumps({"success": order.success, "message": order.message, "order_id": order.order_id}, ensure_ascii=False))
    else:
        print(f"{'OK' if order.success else 'FAIL'}: {order.message}")
    return 0 if order.success else 1


def cmd_positions(args) -> int:
    from sigforge.application.factory import build_app

    app = build_app("paper", with_execution=True)
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    positions = app.pipeline.repo.list_open_positions()
    pending = app.pipeline.list_pending()
    if args.json:
        import json

        payload = {
            "positions": [
                {
                    "position_id": p.position_id,
                    "symbol": p.symbol,
                    "side": p.side,
                    "size": str(p.size),
                    "entry_price": str(p.entry_price),
                }
                for p in positions
            ],
            "pending": [
                {
                    "approval_id": a.approval_id,
                    "symbol": a.intent.symbol,
                    "intent_type": a.intent.intent_type.value,
                    "status": a.status,
                }
                for a in pending
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("=== 持仓 ===")
        if not positions:
            print("(无)")
        for p in positions:
            print(f"  {p.symbol} {p.side} size={p.size} entry={p.entry_price}")
        print("=== 待确认 ===")
        if not pending:
            print("(无)")
        for a in pending:
            print(f"  {a.approval_id} {a.intent.symbol} {a.intent.intent_type.value}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    trade = sub.add_parser("trade", help="[主] L1→L4 后提交 TradeIntent 到 L5")
    trade.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    trade.add_argument("--paper", action="store_true", help="Paper mode (default)")
    trade.add_argument("--testnet", action="store_true", help="Execute on Binance testnet (analysis data stays mainnet)")
    trade.add_argument("--live", action="store_true", help="Execute on Binance mainnet (requires API keys)")
    trade.add_argument("--confirm", action="store_true", help="Auto-confirm pending approval")
    trade.add_argument("--dry-run", action="store_true", help="Risk pre-check only; no orders or approvals")
    trade.add_argument("--json", action="store_true", help="JSON output")
    trade.add_argument(
        "--profile",
        default="live_credible",
        help="分析 profile（默认 live_credible：全层门禁 + preflight）",
    )

    trade_confirm = sub.add_parser("trade-confirm", help="确认待审批交易信号")
    trade_confirm.add_argument("approval_id", help="待确认 approval_id")
    trade_confirm.add_argument("--testnet", action="store_true")
    trade_confirm.add_argument("--live", action="store_true")
    trade_confirm.add_argument("--json", action="store_true")

    positions_cmd = sub.add_parser("positions", help="列出当前持仓与待确认信号")
    positions_cmd.add_argument("--json", action="store_true")


def dispatch(command: str, args) -> int | None:
    if command == "trade":
        return asyncio.run(cmd_trade(args))
    if command == "trade-confirm":
        return cmd_trade_confirm(args)
    if command == "positions":
        return cmd_positions(args)
    return None


from __future__ import annotations

import argparse
import asyncio
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sig-forge", description="SigForge — gated multi-agent trade intent CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="Run L1→L4 analyze pipeline")
    analyze.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    analyze.add_argument("--paper", action="store_true", help="Paper mode (default)")
    analyze.add_argument("--testnet", action="store_true", help="Use Binance testnet + ccxt live data")
    analyze.add_argument("--execute", action="store_true", help="Submit TradeIntent to L5")
    analyze.add_argument("--confirm", action="store_true", help="Auto-confirm pending approval")
    analyze.add_argument("--json", action="store_true", help="JSON output")

    doctor = sub.add_parser("doctor", help="Check testnet API keys and ccxt data connectivity")
    doctor.add_argument("--testnet", action="store_true", default=True, help="Probe testnet (default)")
    doctor.add_argument("symbol", default="BTC/USDT", nargs="?", help="Symbol to probe")
    doctor.add_argument("--json", action="store_true", help="JSON output")

    args = parser.parse_args(argv)
    if args.command == "analyze":
        return asyncio.run(_cmd_analyze(args))
    if args.command == "doctor":
        return asyncio.run(_cmd_doctor(args))
    return 1


async def _cmd_analyze(args) -> int:
    from sigforge.application.factory import AnalyzeService, build_app

    mode = "testnet" if args.testnet else "paper"
    app = build_app(mode, with_execution=args.execute)
    service = AnalyzeService(app)
    result = await service.analyze(
        args.symbol,
        execute=args.execute,
        auto_confirm=args.confirm,
    )
    _print_analyze_result(result, args.json, mode)
    return 0


async def _cmd_doctor(args) -> int:
    from sigforge.application.connectivity import probe_testnet_connectivity

    report = await probe_testnet_connectivity(symbol=args.symbol)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if report.get("ok"):
            print(f"OK testnet connectivity symbol={report['symbol']}")
            print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
            print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
        else:
            print(f"FAIL: {report.get('error')}")
            return 1
    return 0 if report.get("ok") else 1


def _print_analyze_result(result, as_json: bool, mode: str) -> None:
    if as_json:
        payload = {
            "mode": mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "message": result.message,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "order_success": result.order.success if result.order else None,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"mode={mode} trace_id={result.trace_id}")
        print(f"regime={result.regime} events={result.event_count} steps={result.reasoning_steps}")
        if result.decision:
            print(f"decision={result.decision.action} confidence={result.decision.confidence:.2f}")
        if result.intent:
            print(f"intent={result.intent.intent_type.value}")
        if result.message:
            print(f"execution: {result.message}")
        if result.order:
            print(f"order success={result.order.success} amount={result.order.amount}")


if __name__ == "__main__":
    sys.exit(main())

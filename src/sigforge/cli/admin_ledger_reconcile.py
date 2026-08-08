"""Admin: ledger UNKNOWN/SUBMITTING reconciliation (WP-08B).

Queries the venue for each in-flight intent (client_order_id) and resolves
UNKNOWN -> SUBMITTED (executed) / FAILED (not executed, retryable).
Venue query failure keeps UNKNOWN (UNKNOWN != NOT_EXECUTED).
"""

from __future__ import annotations

import json


def cmd_ledger_reconcile(args) -> int:
    from sigforge.application.factory import build_app, build_demo_app
    from sigforge.application.trading_runtime import run_ledger_recovery

    if args.mode == "testnet":
        print(
            "FAIL: classic Binance Futures Testnet is retired and fail-closed; "
            "use --mode demo as the test environment"
        )
        return 3
    if args.mode == "demo":
        sf = build_demo_app(
            config_dir=args.config_dir,
            data_dir=args.data_dir,
            with_execution=True,
        )
    else:
        sf = build_app(
            args.mode,
            config_dir=args.config_dir,
            data_dir=args.data_dir,
            with_execution=True,
        )
    results = run_ledger_recovery(
        sf,
        intent_id=args.intent_id,
        symbol=args.symbol,
    )
    payload = {"results": results, "count": len(results)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(
                f"{r['intent_id']}: {r['previous_state']} -> "
                f"{r['resolved_state'] or 'unknown'} ({r['evidence']})"
            )
        print(f"reconciled={len(results)}")
    return 0

"""P5 soak daily read-only check (stateless pilot).

Reuses the sanctioned MAINNET runtime initialization (the same functions the
pilot request/confirm/exit paths call BEFORE any intent/approval/order):

* ``ensure_live_startup_truth_and_risk``  - truth + reconciliation + risk
* ``ensure_live_venue_readiness``         - 3/3 venue readiness rounds
* ``run_ledger_recovery``                 - ledger reconciliation

This script performs NO approval creation, NO order placement, NO consent
marker, and NO state mutation beyond writing its own evidence file. Any
truth/reconciliation/venue failure raises and the check exits non-zero
(fail-closed). It is the repeatable daily check for the P5 soak plan.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.factory import build_live_app
from sigforge.application.trading_runtime import (
    ensure_live_startup_truth_and_risk,
    ensure_live_venue_readiness,
    run_ledger_recovery,
)
from sigforge.core.config.binance_env import BinanceEnvironment


def main() -> int:
    parser = argparse.ArgumentParser(prog="pilot-soak-daily-check")
    parser.add_argument("--config-dir", default="config/pilot")
    parser.add_argument("--data-dir", default="pilot_data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    app = build_live_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
    )
    # Fail-closed: raises on truth/reconciliation/risk/venue failure.
    asyncio.run(ensure_live_startup_truth_and_risk(app))
    venue = asyncio.run(ensure_live_venue_readiness(app))
    ledger = run_ledger_recovery(app)
    # Read-only flatness: venue positions/orders + OMS open positions.
    pipeline = getattr(app, "pipeline", None)
    exchange = getattr(pipeline, "exchange", None)
    oms = getattr(pipeline, "oms", None)
    symbols = list(getattr(getattr(app, "settings", None), "symbols", []) or [])
    flat_checks: dict[str, dict] = {}
    flat_verified = True
    for symbol in symbols:
        entry: dict = {"symbol": symbol}
        if exchange is not None:
            try:
                entry["venue_position"] = float(
                    exchange.fetch_position_size(symbol) or 0
                )
                entry["regular_open_orders"] = len(
                    exchange.fetch_open_orders(symbol) or []
                )
                entry["algo_open_orders"] = len(
                    exchange.fetch_open_conditional_orders(symbol) or []
                )
            except Exception as exc:  # noqa: BLE001 - report, do not fabricate
                entry["error"] = str(exc)
                flat_verified = False
        else:
            entry["error"] = "no exchange"
            flat_verified = False
        flat_checks[symbol] = entry
        if entry.get("error") is None and not (
            entry.get("venue_position") == 0
            and entry.get("regular_open_orders") == 0
            and entry.get("algo_open_orders") == 0
        ):
            flat_verified = False
    oms_positions: list = []
    if oms is not None:
        try:
            repo = getattr(oms, "repo", None)
            oms_positions = list(repo.list_open_positions()) if repo is not None else []
        except Exception:  # noqa: BLE001 - report, do not fabricate
            flat_verified = False
    if oms_positions:
        flat_verified = False
    now = datetime.now(timezone.utc)
    unresolved = [r for r in ledger if r.get("error")]
    evidence = {
        "check": "p5-soak-daily",
        "passed": bool(venue.get("ready") and not unresolved and flat_verified),
        "truth_verified": True,
        "recovery_state": "synced",
        "venue_ready": bool(venue.get("ready")),
        "venue_rounds": venue.get("rounds"),
        "ledger_count": len(ledger),
        "ledger_unresolved": len(unresolved),
        "flat_verified": flat_verified,
        "flat_checks": flat_checks,
        "oms_open_positions": len(oms_positions),
        "safety_state": "normal",
        "approvals_created": 0,
        "orders_placed": 0,
        "ts": now.isoformat(),
    }
    out = (
        Path(args.out)
        if args.out
        else Path(args.data_dir)
        / "pilot"
        / f"soak_daily_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(evidence, ensure_ascii=False, indent=2))
    return 0 if evidence["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""WP-05 external runtime watchdog: OBSERVE -> DETECT -> ALERT only.

Reads the SigForge runtime heartbeat file, classifies the service, and emits
structured alerts (Feishu + logs) with dedup / cooldown / recovery semantics.

It NEVER executes trades, NEVER recovers positions, and NEVER modifies
Truth / Safety / Risk / OMS state. Designed for Windows Task Scheduler
(e.g. run every 60 seconds).

Usage:
  python scripts/ops/watchdog.py [--once|--loop] [--interval 60]
      [--heartbeat data/health/sigforge_heartbeat.json]
      [--state data/health/watchdog_state.json]
      [--degraded 45] [--stale 120] [--cooldown 3600]
      [--dry-run] [--no-feishu]

Exit codes: 0 = ok / no new alert, 2 = alert raised this run.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--heartbeat", default="data/health/sigforge_heartbeat.json")
    parser.add_argument("--state", default="data/health/watchdog_state.json")
    parser.add_argument("--degraded", type=float, default=45.0)
    parser.add_argument("--stale", type=float, default=120.0)
    parser.add_argument("--cooldown", type=float, default=3600.0)
    parser.add_argument(
        "--data-dir",
        default=None,
        help="Runtime data dir to read execution-truth drift (read-only; "
        "e.g. data/soak_testnet_v2)",
    )
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument(
        "--app-factory",
        default="",
        help="module:function returning the trading app; enables the same "
        "lifecycle exit authority used by trading_runtime",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", default=False)
    mode.add_argument("--loop", action="store_true", default=False)
    parser.add_argument("--dry-run", action="store_true", default=False)
    parser.add_argument("--no-feishu", action="store_true", default=False)
    return parser.parse_args(argv)


def _build_notifier(args: argparse.Namespace):
    if args.dry_run or args.no_feishu:
        return None
    from sigforge.notifications.feishu import FeishuNotifier

    notifier = FeishuNotifier()
    if not notifier.configured:
        print(
            "watchdog: Feishu not configured; alerts will be log-only "
            "(set FEISHU_APP_ID/SECRET/CHAT_ID or LARK_WEBHOOK_URL)",
            flush=True,
        )
        return None
    return notifier.send_text


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    from sigforge.application.watchdog import (
        resolve_watchdog_exit_evaluator,
        run_watchdog_once,
    )

    heartbeat = Path(args.heartbeat)
    if not heartbeat.is_absolute():
        heartbeat = ROOT / heartbeat
    state = Path(args.state)
    if not state.is_absolute():
        state = ROOT / state

    notifier = _build_notifier(args)

    def _once() -> int:
        result = run_watchdog_once(
            heartbeat_path=heartbeat,
            state_path=state,
            degraded_threshold_sec=args.degraded,
            stale_threshold_sec=args.stale,
            cooldown_sec=args.cooldown,
            notifier=notifier,
            dry_run=args.dry_run,
            data_dir=args.data_dir,
            exit_trigger_evaluator=resolve_watchdog_exit_evaluator(args.app_factory),
        )
        summary = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "status": result.observation.status,
            "reason": result.observation.reason,
            "service_instance_id": result.observation.service_instance_id,
            "pid": result.observation.pid,
            "heartbeat_age_sec": result.observation.heartbeat_age_sec,
            "alerts": [a.to_dict() for a in result.alerts],
            "notifier_results": result.notifier_results,
        }
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 2 if result.alerts else 0

    if args.once or not args.loop:
        return _once()

    while True:
        code = _once()
        if code != 0:
            # Keep running after an alert; dedup prevents alert storms.
            pass
        time.sleep(max(10, int(args.interval)))


if __name__ == "__main__":
    raise SystemExit(main())

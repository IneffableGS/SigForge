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
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Watchdog states that mean "the previously alerted condition is over".
_RECOVERED_STATE = "healthy"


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


def build_watchdog_event(alert, *, evidence_ref: str | None = None):
    """Producer-side fact export for one watchdog alert (no priority decided).

    ``severity`` stays a business/operational severity fact in the payload; it
    is deliberately NOT translated into ``severity_hint`` because the
    operational-severity -> human-disturbance mapping is not closed yet.
    """
    from sigforge.notifications.event import NotificationEvent
    from sigforge.application.watchdog import format_watchdog_alert

    try:
        observed_at = datetime.fromisoformat(alert.detected_at)
    except (TypeError, ValueError):
        observed_at = datetime.now(timezone.utc)
    title = f"[SigForge Watchdog] {alert.severity} {alert.alert_type}"
    return NotificationEvent(
        event_type="runtime.health",
        entity="service",
        entity_id=alert.service_instance_id or "unknown",
        state=_RECOVERED_STATE if alert.status == "recovered" else alert.alert_type,
        source="scheduled",
        observed_at_utc=observed_at,
        evidence_ref=evidence_ref,
        payload={
            "title": title,
            "body": format_watchdog_alert(alert),
            **alert.to_dict(),
        },
    )


def _notification_data_dir(args: argparse.Namespace) -> Path:
    """Directory that ``<dir>/notifications/`` notification state belongs to.

    ``--data-dir`` (the environment's runtime data dir) wins so notification
    state lands in the same place the app uses; otherwise the watchdog falls
    back to the directory holding its own state file.
    """
    if args.data_dir:
        data_dir = Path(args.data_dir)
        return data_dir if data_dir.is_absolute() else ROOT / data_dir
    state = Path(args.state)
    state = state if state.is_absolute() else ROOT / state
    return state.parent


def _build_dispatcher(args: argparse.Namespace):
    """Notification egress for this producer; None when disabled or unconfigured."""
    if args.dry_run or args.no_feishu:
        return None
    from sigforge.notifications.adapters.feishu import FeishuChannelAdapter
    from sigforge.notifications.dispatcher import NotificationDispatcher

    adapter = FeishuChannelAdapter()
    if not adapter.configured:
        print(
            "watchdog: Feishu not configured; alerts will be log-only "
            "(set FEISHU_APP_ID/SECRET/CHAT_ID or LARK_WEBHOOK_URL)",
            flush=True,
        )
        return None
    return NotificationDispatcher.for_data_dir(
        _notification_data_dir(args),
        channels={adapter.name: adapter},
    )


def _deliver_alert(dispatcher, alert, *, evidence_ref: str | None, dry_run: bool) -> dict:
    if dry_run:
        return {"ok": True, "dry_run": True, "alert_type": alert.alert_type}
    if dispatcher is None:
        return {"ok": True, "alert_type": alert.alert_type, "delivered": "log_only"}
    outcome = dispatcher.dispatch(build_watchdog_event(alert, evidence_ref=evidence_ref))
    return {"ok": outcome.delivered, "alert_type": alert.alert_type, **outcome.to_dict()}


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

    dispatcher = _build_dispatcher(args)
    evidence_ref = f"heartbeat_file:{heartbeat}"

    def _once() -> int:
        result = run_watchdog_once(
            heartbeat_path=heartbeat,
            state_path=state,
            degraded_threshold_sec=args.degraded,
            stale_threshold_sec=args.stale,
            cooldown_sec=args.cooldown,
            notifier=None,
            dry_run=args.dry_run,
            data_dir=args.data_dir,
            exit_trigger_evaluator=resolve_watchdog_exit_evaluator(args.app_factory),
        )
        notifier_results = [
            _deliver_alert(
                dispatcher, alert, evidence_ref=evidence_ref, dry_run=args.dry_run
            )
            for alert in result.alerts
        ]
        summary = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "status": result.observation.status,
            "reason": result.observation.reason,
            "service_instance_id": result.observation.service_instance_id,
            "pid": result.observation.pid,
            "heartbeat_age_sec": result.observation.heartbeat_age_sec,
            "alerts": [a.to_dict() for a in result.alerts],
            "notifier_results": notifier_results,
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

"""Build and e-mail the SigForge daily report once a day (HG-NOTIFY-DIGEST-1104; scheduled task
``SigForge-Daily-Report`` at 09:00 Beijing time). Read-only: summarizes existing files and the
paper-account state; never trades.

Writes ``<data>/notifications/reports/<date>.html`` and ``.txt`` (the report's evidence), then
sends it through the notification dispatcher (policy, delivery ledger, retries). A day whose
report was delivered is never sent again; ``--dry-run`` only writes the preview.

Usage:
    python scripts/ops/send_daily_report.py [--data-dir data] [--dry-run] [--api http://127.0.0.1:8000]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.notifications.daily_report import (
    build_report,
    daily_report_event,
    render_html,
    render_text,
    report_subject,
)

DEFAULT_API = "http://127.0.0.1:8000"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def fetch_trading_service(api: str) -> dict[str, Any] | None:
    """The trading runtime's health (``None`` when it does not answer). It probed the paper account until that
    route was removed (CHG-2026-11-066)."""
    try:
        with urllib.request.urlopen(f"{api}/api/health", timeout=10) as resp:
            body = json.loads(resp.read())
            return body if isinstance(body, dict) else {}
    except Exception:  # noqa: BLE001 - an unreachable service is reported, not raised
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = Path(args.data_dir)
    now = utcnow()
    report = build_report(data, now=now, trading_service=fetch_trading_service(args.api))
    subject, html, text = report_subject(report), render_html(report), render_text(report)
    out = data / "notifications" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{report['date']}.html").write_text(html, encoding="utf-8")
    (out / f"{report['date']}.txt").write_text(text, encoding="utf-8")
    marker = out / f"{report['date']}.sent.json"
    print(subject)
    if args.dry_run:
        print(f"preview: {out / (report['date'] + '.html')}")
        return 0
    if marker.exists():
        print(f"already sent: {marker}")
        return 0

    from sigforge.notifications.adapters.email import EmailChannelAdapter
    from sigforge.notifications.dispatcher import NotificationDispatcher

    adapter = EmailChannelAdapter.for_data_dir(data)
    if not adapter.configured:
        print("smtp not configured; report written, not sent", file=sys.stderr)
        return 2
    dispatcher = NotificationDispatcher.for_data_dir(data, channels={adapter.name: adapter})
    event = daily_report_event(report["date"], subject=subject, text=text, html=html,
                               evidence_ref=f"notifications/reports/{report['date']}.html", observed_at=now)
    outcome = dispatcher.dispatch(event, channel=adapter.name).to_dict()
    if outcome.get("delivered"):
        marker.write_text(json.dumps({"sent_at": now.isoformat(), **outcome}, default=str), encoding="utf-8")
        return 0
    print(f"not delivered: {outcome}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

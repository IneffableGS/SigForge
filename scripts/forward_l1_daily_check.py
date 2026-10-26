"""Forward self-collection daily check (read-only + auto audit of sealed days).

Reads the collector heartbeat and root status, classifies liveness, detects
newly sealed UTC days since the last check, and automatically runs the spike
audit for each newly sealed day. Evidence is appended under
``{root}/checks/``; the last-seen sealed set is persisted in
``{root}/checks/state.json``. No data is modified; partial days are never
treated as certification data.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer1_data.sources.bookticker.forward_check import (
    liveness_state,
    new_sealed_days,
)
from sigforge.layer1_data.sources.bookticker.heartbeat import heartbeat_path
from sigforge.layer1_data.sources.bookticker.status import root_status


def main() -> int:
    parser = argparse.ArgumentParser(prog="forward-l1-daily-check")
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    root = Path(args.root)

    hb = None
    hb_path = heartbeat_path(root)
    if hb_path.exists():
        hb = json.loads(hb_path.read_text(encoding="utf-8"))
    live = liveness_state(hb)
    status = root_status(root=root)

    checks_dir = root / "checks"
    checks_dir.mkdir(parents=True, exist_ok=True)
    state_path = checks_dir / "state.json"
    previous_sealed: set[str] = set()
    if state_path.exists():
        previous_sealed = set(
            json.loads(state_path.read_text(encoding="utf-8")).get(
                "sealed_days", []
            )
        )

    new_days = new_sealed_days(status["days"], previous_sealed=previous_sealed)
    audits: dict[str, dict] = {}
    for day in new_days:
        audits[day] = _run_audit(root, day)

    now = datetime.now(timezone.utc)
    evidence = {
        "check": "forward-l1-daily",
        "ts": now.isoformat(),
        "liveness": live,
        "heartbeat": status["heartbeat"],
        "verdict": status["verdict"],
        "days": status["days"],
        "new_sealed_days": new_days,
        "audits": audits,
    }
    out = checks_dir / f"daily_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    out.write_text(json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8")
    state_path.write_text(
        json.dumps(
            {
                "sealed_days": sorted(
                    d
                    for d, info in status["days"].items()
                    if info.get("sealed")
                ),
                "updated_at": now.isoformat(),
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


def _run_audit(root: Path, day: str) -> dict:
    from datetime import timedelta

    from sigforge.layer1_data.sources.bookticker.audit import run_spike_audit
    from sigforge.layer7_evolution.research.regime_mean_reversion import PANEL_SYMBOLS

    day_dt = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    try:
        report = run_spike_audit(
            root=root,
            store_path=root / "spike.db",
            symbols=list(PANEL_SYMBOLS),
            start_day=day_dt,
            end_day=day_dt,
            snapshot_dir=root / "snapshot",
        )
        return {
            "day": day,
            "verdict": report.get("verdict"),
            "fail_reasons": report.get("fail_reasons", []),
            "audited": True,
        }
    except Exception as exc:  # noqa: BLE001 - record, never fabricate
        return {"day": day, "audited": False, "error": str(exc)}


if __name__ == "__main__":
    raise SystemExit(main())

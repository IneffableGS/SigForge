#!/usr/bin/env python3
"""Generate Day14 Native Testnet Soak Report (ops-only)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ops.day14_aggregate import (  # noqa: E402
    aggregate_day14_review,
    write_day14_aggregate,
)
from tools.ops.metrics_collector import collect_metrics  # noqa: E402
from tools.ops.paths import OPS_DIR, ensure_ops_dirs  # noqa: E402
from tools.ops.report_render import render_day14_markdown  # noqa: E402
from tools.ops.soak_calendar import SOAK_DAY14_LOCAL, continuous_running_days  # noqa: E402


def decide_operational_verdict(metrics, aggregate: dict) -> tuple[str, str]:
    rate = aggregate.get("recovery_pass_rate")
    if rate is None:
        rate = metrics.recovery_pass_rate
    drills = aggregate.get("restart_drill_results") or []
    drill_pass = [d for d in drills if d.get("verdict") == "PASS"]
    drill_fail = [d for d in drills if d.get("verdict") == "FAIL"]
    days = int(aggregate.get("uptime_days") or continuous_running_days())
    pmr = aggregate.get("position_match_rate")

    if days < 14:
        return (
            "CONDITIONAL GO",
            f"Report generated before Day14 (uptime_days={days}). Not a final gate.",
        )
    if drill_fail:
        return (
            "NO-GO",
            f"Restart drill FAIL present ({len(drill_fail)}). Continue soak or remediate ops issues.",
        )
    if rate is not None and float(rate) < 0.95:
        return (
            "CONDITIONAL GO",
            f"Recovery PASS rate {float(rate):.2%} < 95%. Review incidents before Live.",
        )
    if pmr is not None and float(pmr) < 0.95:
        return (
            "CONDITIONAL GO",
            f"Position match rate {float(pmr):.2%} < 95%.",
        )
    if metrics.live_alpha < 3:
        return (
            "CONDITIONAL GO",
            "live_alpha count below Mini Soak baseline (3).",
        )
    if len(drill_pass) < 3 and datetime.now().date() >= SOAK_DAY14_LOCAL.date():
        return (
            "CONDITIONAL GO",
            f"Expected 3 planned drills; have {len(drill_pass)} PASS.",
        )
    return (
        "GO",
        "Aggregate metrics and drills support Operational Stability. Code Freeze may be "
        "lifted after human review. Promotion / Small Capital Live still require separate "
        "Runbook HITL — not automatic.",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Allow report before Day14")
    args = parser.parse_args()
    ensure_ops_dirs()

    days = continuous_running_days()
    if days < 14 and not args.force:
        print(f"Day14 not reached (day={days}). Use --force for draft report.", file=sys.stderr)
        return 1

    metrics = collect_metrics()
    aggregate = aggregate_day14_review(
        uptime_days=days,
        recovery_pass_rate=metrics.recovery_pass_rate,
        fill_success_rate=metrics.fill_success_rate,
        incident_count=metrics.incident_count,
    )
    write_day14_aggregate(aggregate)

    verdict, rationale = decide_operational_verdict(metrics, aggregate)
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "continuous_running_days": days,
        "metrics": metrics.as_dict(),
        "aggregate": aggregate,
        "drills": aggregate.get("restart_drill_results") or [],
        "operational_verdict": verdict,
        "verdict_rationale": rationale,
        "code_freeze_lift_allowed": verdict == "GO",
        "promotion_forbidden_until_hitl": True,
        "freeze_rules": [
            "no automatic strategy trading",
            "no alpha optimization",
            "no new features",
            "no architecture changes",
        ],
    }
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    json_path = OPS_DIR / f"day14-soak-report-{stamp}.json"
    md_path = OPS_DIR / f"day14-soak-report-{stamp}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_day14_markdown(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "operational_verdict": verdict,
                "aggregate": str(OPS_DIR / "day14-aggregate.json"),
                "json": str(json_path),
                "md": str(md_path),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

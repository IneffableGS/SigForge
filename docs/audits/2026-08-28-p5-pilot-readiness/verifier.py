"""Independent P5 / pilot-readiness verifier (no runner memory).

Re-reads published evidence and recomputes P5 duration/continuity, verifies
the daily check output, the P4/restart prerequisites, the pilot readiness
matrix classification, the candidate state, and that no order/approval was
created by the daily check. Verifier PASS means the recorded state is
consistent and fail-closed; it does not itself make P5 PASS.
"""

from __future__ import annotations

import glob
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parent
REPO = EVIDENCE_DIR.parents[2]
SOAK_DIR = REPO / "pilot_data" / "pilot"

P5_DAY0 = datetime(2026, 8, 22, 11, 48, 5, tzinfo=timezone.utc)
THRESHOLD_DAYS = 7
P4_REQUIRED = 3


def main() -> int:
    problems: list[str] = []
    checks: dict = {}

    daily_files = sorted(glob.glob(str(SOAK_DIR / "soak_daily_*.json")))
    days_with_evidence = sorted(
        {Path(f).name.split("_")[2][:8] for f in daily_files}
    )
    checks["daily_evidence_days"] = days_with_evidence
    missing = sorted(
        d.strftime("%Y%m%d")
        for d in (
            datetime(2026, 8, 22, tzinfo=timezone.utc)
            + timedelta(days=i)
            for i in range(7)
        )
        if d.strftime("%Y%m%d") not in days_with_evidence
    )
    checks["missing_days_in_first_7"] = missing

    today = json.loads(
        (EVIDENCE_DIR / "p5_daily_check_20260828T142733Z.json").read_text(encoding="utf-8")
    )
    checks["today_daily_check"] = {
        "passed": today.get("passed"),
        "approvals_created": today.get("approvals_created"),
        "orders_placed": today.get("orders_placed"),
        "flat_verified": today.get("flat_verified"),
        "venue_ready": today.get("venue_ready"),
        "truth_verified": today.get("truth_verified"),
        "ts": today.get("ts"),
    }
    if today.get("passed") is not True:
        problems.append("today daily check not passed")
    if today.get("approvals_created") != 0 or today.get("orders_placed") != 0:
        problems.append("daily check created approvals/orders")
    if today.get("flat_verified") is not True or today.get("venue_ready") is not True:
        problems.append("daily check flat/venue not verified")

    now = datetime.fromisoformat(today["ts"])
    elapsed = now - P5_DAY0
    target = P5_DAY0 + timedelta(days=THRESHOLD_DAYS)
    remaining = target - now
    checks["p5_time"] = {
        "day0": P5_DAY0.isoformat(),
        "now": now.isoformat(),
        "elapsed_days": round(elapsed.total_seconds() / 86400, 4),
        "remaining_hours": round(remaining.total_seconds() / 3600, 2),
        "threshold_days": THRESHOLD_DAYS,
    }
    if elapsed.total_seconds() / 86400 < THRESHOLD_DAYS:
        checks["p5_verdict"] = "P5_WAITING_FOR_EXTERNAL_CONDITION"
    else:
        checks["p5_verdict"] = "P5_ELAPSED_MEET"

    readiness = json.loads(
        (EVIDENCE_DIR / "p5_pilot_readiness.json").read_text(encoding="utf-8")
    )
    recorded_gap = sorted(
        d.replace("-", "") for d in readiness["p5"]["consecutive_daily_evidence_gap_days"]
    )
    if recorded_gap != missing:
        problems.append(f"recorded gap {recorded_gap} != recomputed {missing}")
    if readiness["p5"]["continuity_established"] is not False:
        problems.append("continuity_established must be false (evidence gap)")
    if readiness["p5"]["elapsed_days"] != round(elapsed.total_seconds() / 86400, 4):
        problems.append("recorded elapsed days mismatch")
    if readiness["p5"]["remaining_hours_to_7d"] != round(remaining.total_seconds() / 3600, 2):
        problems.append("recorded remaining hours mismatch")
    checks["readiness"] = {
        "verdict": readiness["p5"]["verdict"],
        "candidate": readiness["candidate"]["certified_candidate"],
        "real_trading_eligible": readiness["real_trading_eligible"],
        "matrix_categories": sorted(readiness["pilot_readiness_matrix"]),
    }
    if readiness["p5"]["verdict"] != "P5_WAITING_FOR_EXTERNAL_CONDITION":
        problems.append("readiness verdict not WAITING")
    if readiness["candidate"]["certified_candidate"] != "NONE":
        problems.append("candidate state changed")
    if readiness["real_trading_eligible"] is not False:
        problems.append("REAL_TRADING_ELIGIBLE changed")

    p4_report = (REPO / "docs/audits/2026-08-22-post-p4-controlled-execution-report.md").read_text(encoding="utf-8")
    p4_ok = "P4 = PASS" in p4_report and "Restart / Recovery drill" in p4_report
    checks["p4_prerequisite"] = {"report_p4_pass": p4_ok, "required_round_trips": P4_REQUIRED, "evidence": "4 mainnet round-trips (P3+3xP4)"}
    if not p4_ok:
        problems.append("P4 evidence missing")

    report = {
        "harness": str(Path(__file__).relative_to(REPO)),
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
        "checks": checks,
    }
    (EVIDENCE_DIR / "verify_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

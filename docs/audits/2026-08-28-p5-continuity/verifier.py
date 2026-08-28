"""Independent P5 continuity verifier (no runner memory).

Re-reads the published continuity state and the raw daily evidence files, and
recomputes the chain. It never imports runner state. For day-0 it validates
the anchored daily check. For future days it reports them as pending (not
missing). P5 PASS is only emitted when >= 7 qualifying UTC days exist with all
contract conditions true.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parent
REPO = EVIDENCE_DIR.parents[2]
SOAK_DIR = REPO / "pilot_data" / "pilot"

MIN_DAYS = 7


def main() -> int:
    problems: list[str] = []
    state = json.loads((EVIDENCE_DIR / "p5_continuity_state.json").read_text(encoding="utf-8"))
    day0_doc = json.loads((EVIDENCE_DIR / "day0_daily_check_20260828T144325Z.json").read_text(encoding="utf-8"))

    # --- day-0 anchor validation ---
    anchor_ts = state["day0_anchor_ts_utc"]
    checks: dict = {
        "day0": state["day0_utc"],
        "anchor_ts": anchor_ts,
        "completion_target": state["completion_target_utc"],
        "chain_days": state["chain_days_utc"],
    }
    if day0_doc.get("passed") is not True:
        problems.append("day-0 check not passed")
    if day0_doc.get("approvals_created") != 0 or day0_doc.get("orders_placed") != 0:
        problems.append("day-0 check created approvals/orders")
    if day0_doc.get("flat_verified") is not True or day0_doc.get("venue_ready") is not True:
        problems.append("day-0 flat/venue not verified")
    if day0_doc.get("truth_verified") is not True or day0_doc.get("recovery_state") != "synced":
        problems.append("day-0 truth/recovery not verified")
    if day0_doc.get("ts") != anchor_ts:
        problems.append(f"day-0 ts mismatch {day0_doc.get('ts')} != {anchor_ts}")

    # --- continuity recomputation ---
    anchor = datetime.fromisoformat(anchor_ts)
    completion = anchor + timedelta(hours=168)
    expected_days = [(anchor + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(MIN_DAYS)]
    checks["recomputed_days"] = expected_days
    if state["chain_days_utc"] != expected_days:
        problems.append("chain days mismatch")
    if state["completion_target_utc"] != completion.isoformat():
        problems.append("completion target mismatch")

    qualifying: list[str] = []
    now = datetime.now(timezone.utc)
    for day in expected_days:
        day_files = sorted(SOAK_DIR.glob(f"soak_daily_{day.replace('-', '')}*.json"))
        if not day_files:
            if day == "2026-08-28":
                problems.append("day-0 evidence file missing in soak dir")
            continue  # future/pending days are not failures yet
        # Only the anchored post-approval file counts for day-0.
        if day == "2026-08-28":
            valid = [f for f in day_files if f.name == "soak_daily_20260828T144325Z.json"]
            if not valid:
                problems.append("day-0 anchored file not found")
                continue
            day_files = valid
        for f in day_files:
            doc = json.loads(f.read_text(encoding="utf-8"))
            if (
                doc.get("passed") is True
                and doc.get("truth_verified") is True
                and doc.get("recovery_state") == "synced"
                and doc.get("venue_ready") is True
                and doc.get("flat_verified") is True
                and doc.get("approvals_created") == 0
                and doc.get("orders_placed") == 0
                and doc.get("safety_state") == "normal"
            ):
                qualifying.append(day)
            else:
                problems.append(f"{day}: daily check not fully qualifying")
    checks["qualifying_days"] = qualifying
    checks["now_utc"] = now.isoformat()
    checks["remaining_hours"] = round((completion - now).total_seconds() / 3600, 2)

    if len(qualifying) >= MIN_DAYS:
        checks["p5_verdict"] = "P5_PASS"
    else:
        checks["p5_verdict"] = "P5_IN_PROGRESS"
    if state["status"] != checks["p5_verdict"]:
        problems.append(f"state status {state['status']} != recomputed {checks['p5_verdict']}")
    if checks["p5_verdict"] == "P5_PASS":
        if len(qualifying) != MIN_DAYS or len(set(qualifying)) != MIN_DAYS:
            problems.append("qualifying days inconsistent with PASS")
    else:
        # While in progress, only day-0 is due; any other past due day missing is a failure.
        past_due = [d for d in expected_days if d < now.strftime("%Y-%m-%d")]
        checks["past_due_missing"] = [d for d in past_due if d not in qualifying]
        if checks["past_due_missing"]:
            problems.append(f"past-due day missing: {checks['past_due_missing']}")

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

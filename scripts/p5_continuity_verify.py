"""Independent P5 continuity verifier (independent of the supervisor).

Re-reads the continuity state and the raw daily evidence envelopes and
recomputes the chain from scratch. It deliberately does not import the
supervisor or trust its verdict, and it classifies a past-due UTC day without
qualifying evidence as a failure — so a stalled chain can never be reported
as merely "in progress".

Verdicts:
  P5_PASS        >= 7 qualifying UTC days, no failed/missing day
  P5_FAIL_CLOSED any failed or missing day
  P5_IN_PROGRESS no failure yet, fewer than 7 qualifying days
  NO_ACTIVE_CHAIN the state declares no running chain (day-0 not established)

Exit codes: 0 PASS, 1 FAIL_CLOSED / IN_PROGRESS, 3 missing inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_DAYS = 7


def _parse(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _fingerprint(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _qualifies(payload: dict) -> bool:
    return bool(
        payload.get("passed") is True
        and payload.get("truth_verified") is True
        and payload.get("recovery_state") == "synced"
        and payload.get("venue_ready") is True
        and payload.get("flat_verified") is True
        and payload.get("approvals_created") == 0
        and payload.get("orders_placed") == 0
        and payload.get("safety_state") == "normal"
    )


def _legacy_day_payloads(
    day: str, *, legacy_dir: Path | None, anchored_file: str | None
) -> list[dict]:
    """Raw daily check files of the pre-envelope chains (pilot_data layout)."""
    if legacy_dir is None:
        return []
    if anchored_file:
        path = Path(anchored_file)
        candidate = path if path.is_absolute() else ROOT / path
        if candidate.is_file():
            return [json.loads(candidate.read_text(encoding="utf-8"))]
        return []
    out: list[dict] = []
    for path in sorted(legacy_dir.glob(f"soak_daily_{day.replace('-', '')}*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def verify(
    state_path: Path,
    *,
    now: datetime | None = None,
    legacy_pilot_dir: Path | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    problems: list[str] = []
    state = json.loads(state_path.read_text(encoding="utf-8"))
    anchor_raw = state.get("day0_anchor_ts_utc")
    declared_status = state.get("status")
    if not anchor_raw:
        return {
            "harness": str(Path(__file__).relative_to(ROOT)),
            "verdict": "NO_ACTIVE_CHAIN",
            "problems": ["state declares no day-0 anchor (no chain established)"],
            "checks": {"declared_status": declared_status},
        }
    anchor = _parse(anchor_raw)
    expected = [(anchor + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(MIN_DAYS)]
    if state.get("chain_days_utc") != expected:
        problems.append("chain_days mismatch with anchor")
    completion = anchor + timedelta(hours=168)
    if _parse(state["completion_target_utc"]) != completion:
        problems.append("completion_target mismatch with anchor")
    if state.get("day0_utc") != anchor.strftime("%Y-%m-%d"):
        problems.append("day0_utc mismatch with anchor ts")

    evidence_dir = state_path.parent / "daily"
    qualifying: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    fingerprint_mismatch: list[str] = []
    today = now.strftime("%Y-%m-%d")
    for day in expected:
        path = evidence_dir / f"{day}.json"
        if not path.is_file():
            anchored = (state.get("expected_daily_evidence") or {}).get(day)
            payloads = _legacy_day_payloads(
                day, legacy_dir=legacy_pilot_dir, anchored_file=anchored
            )
            if payloads:
                if any(_qualifies(p) for p in payloads):
                    qualifying.append(day)
                else:
                    failed.append(day)
            elif day < today:
                missing.append(day)
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        payload = doc.get("payload") or {}
        stored_fp = doc.get("evidence_fingerprint")
        if stored_fp and stored_fp != _fingerprint(payload):
            fingerprint_mismatch.append(day)
        if doc.get("date_utc") != day:
            problems.append(f"{day}: envelope date mismatch")
        if doc.get("check_exit_code") not in (0, None) and not _qualifies(payload):
            problems.append(f"{day}: check exit {doc.get('check_exit_code')} without qualifying payload")
        if _qualifies(payload):
            qualifying.append(day)
        else:
            failed.append(day)
    if fingerprint_mismatch:
        problems.append(f"evidence fingerprint mismatch: {fingerprint_mismatch}")

    if failed or missing:
        verdict = "P5_FAIL_CLOSED"
    elif len(qualifying) >= MIN_DAYS:
        verdict = "P5_PASS"
    else:
        verdict = "P5_IN_PROGRESS"

    if declared_status != verdict and not (
        {declared_status, verdict} <= {"P5_FAIL_CLOSED", "P5_STALE"}
    ):
        problems.append(f"state status {declared_status} != recomputed {verdict}")
    if verdict == "P5_PASS" and len(set(qualifying)) != MIN_DAYS:
        problems.append("PASS claimed without 7 distinct qualifying days")

    final_verdict = (
        "FAIL"
        if problems or verdict in ("P5_FAIL_CLOSED",)
        else "PASS"
        if verdict == "P5_PASS"
        else "IN_PROGRESS"
    )
    return {
        "harness": str(Path(__file__).relative_to(ROOT)),
        "verdict": final_verdict,
        "problems": problems,
        "checks": {
            "declared_status": declared_status,
            "recomputed_status": verdict,
            "anchor_ts": anchor_raw,
            "expected_days": expected,
            "qualifying_days": qualifying,
            "failed_days": failed,
            "missing_days": missing,
            "now_utc": now.isoformat(),
            "remaining_hours": round((completion - now).total_seconds() / 3600, 2),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="p5-continuity-verify")
    parser.add_argument("--state", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument(
        "--legacy-pilot-evidence",
        default=None,
        help=(
            "pre-envelope chains only: directory holding soak_daily_*.json "
            "(e.g. pilot_data/pilot). Disabled by default so new chains must "
            "present envelopes."
        ),
    )
    args = parser.parse_args(argv)
    state_path = Path(args.state)
    if not state_path.is_file():
        print(json.dumps({"verdict": "ERROR", "error": f"missing {state_path}"}))
        return 3
    report = verify(
        state_path,
        legacy_pilot_dir=Path(args.legacy_pilot_evidence)
        if args.legacy_pilot_evidence
        else None,
    )
    out = Path(args.out) if args.out else state_path.parent / "verify_report.json"
    if out.exists() and args.out is None:
        # Never silently overwrite a published verification report: historical
        # evidence must stay immutable. Pass --out to write elsewhere.
        print(
            json.dumps(
                {
                    "verdict": "REFUSED",
                    "error": f"{out} already exists; pass --out to write a new report",
                }
            )
        )
        return 3
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["verdict"] == "NO_ACTIVE_CHAIN":
        return 0
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

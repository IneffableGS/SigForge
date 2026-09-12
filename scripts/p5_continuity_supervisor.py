"""P5 continuity supervisor — observation / scheduling / evidence only.

Purpose: make "one formal read-only daily check per UTC day" survive without
human memory, and make a missing day visible as FAIL instead of silently
leaving the chain at ``P5_IN_PROGRESS``.

It never trades, never creates approvals, never runs a round-trip, and never
claims continuity it cannot prove:

* the chain it operates on is the one the repository governance points at
  (``config/governance.yaml`` -> ``inputs.p5_state_path``);
* a chain is only *active* while its status is ``P5_IN_PROGRESS``; terminal
  statuses (``P5_FAIL_CLOSED`` / ``P5_PASS``) make this script inert;
* evidence always comes from the sanctioned read-only daily check
  (``scripts/pilot_soak_daily_check.py``), never from this script's optimism;
* every derived state is recomputed from evidence files, never asserted;
* a past-due UTC day without qualifying evidence => ``missing_days`` =>
  ``P5_FAIL_CLOSED`` (no backfill, no reconstruction, no auto new chain).

Subcommands:
  status     read-only report of the derived chain state
  run-daily  run today's formal daily check (idempotent: one per UTC day)
  watchdog   intra-day liveness: flags STALE when today's evidence is late
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DAILY_CHECK = ROOT / "scripts" / "pilot_soak_daily_check.py"
GOVERNANCE_CONFIG = ROOT / "config" / "governance.yaml"
DEFAULT_HEALTH_PATH = ROOT / "data" / "p5_continuity" / "health.json"

MIN_DAYS = 7
DURATION_HOURS = 168
ACTIVE_STATUS = "P5_IN_PROGRESS"
FAILED_STATUS = "P5_FAIL_CLOSED"
PASS_STATUS = "P5_PASS"
SUPERVISOR_VERSION = "p5-supervisor-1"
# Intra-day staleness: today's formal check is due by this UTC hour. The
# authoritative "a whole day was missed" rule is the past-due rule below.
DAILY_DUE_HOUR_UTC = 4
NO_CHAIN = "NO_ACTIVE_CHAIN"
ALREADY_DONE = "ALREADY_DONE_TODAY"
RUN_DAILY = "RUN_DAILY"
TERMINAL = "CHAIN_TERMINAL"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def governance_state_path(config_path: Path = GOVERNANCE_CONFIG) -> Path:
    """The chain the repository governance currently tracks (single source)."""
    try:
        import yaml

        doc = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        rel = (doc.get("inputs") or {})["p5_state_path"]
    except Exception:  # noqa: BLE001 - fail loud below, never guess silently
        raise SystemExit(f"cannot read p5_state_path from {config_path}")
    return ROOT / rel


def parse_ts(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def expected_chain_days(anchor_ts: str) -> list[str]:
    anchor = parse_ts(anchor_ts)
    return [(anchor + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(MIN_DAYS)]


def evidence_fingerprint(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def qualifying_payload(payload: dict) -> bool:
    """The P5 daily acceptance predicate (unchanged from the original spec)."""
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


def classify_chain(
    state: dict, *, now: datetime, evidence: dict[str, dict]
) -> dict:
    """Recompute the chain from evidence only (never trust the stored verdict)."""
    days = expected_chain_days(state["day0_anchor_ts_utc"])
    today = now.strftime("%Y-%m-%d")
    qualifying: list[str] = []
    failed: list[str] = []
    missing: list[str] = []
    pending: list[str] = []
    for day in days:
        payload = evidence.get(day)
        if payload is None:
            if day < today:
                missing.append(day)
            else:
                pending.append(day)
            continue
        if qualifying_payload(payload):
            qualifying.append(day)
        else:
            failed.append(day)
    if failed or missing:
        status = FAILED_STATUS
    elif len(qualifying) >= MIN_DAYS:
        status = PASS_STATUS
    else:
        status = ACTIVE_STATUS
    return {
        "expected_days": days,
        "qualifying_days": qualifying,
        "failed_days": failed,
        "missing_days": missing,
        "pending_days": pending,
        "status": status,
        "today_utc": today,
    }


def decide_daily_action(state: dict, *, now: datetime) -> tuple[str, str]:
    status = state.get("status")
    if status != ACTIVE_STATUS:
        if status == FAILED_STATUS:
            return TERMINAL, "chain is FAIL_CLOSED (no automatic new chain)"
        if status == PASS_STATUS:
            return TERMINAL, "chain already PASS"
        return NO_CHAIN, f"no active P5 chain (status={status})"
    completion = parse_ts(state["completion_target_utc"])
    if now >= completion and len(state.get("qualifying_days") or []) < MIN_DAYS:
        return TERMINAL, "completion target passed without 7 qualifying days"
    return RUN_DAILY, "daily check due or verification required"


def daily_evidence_dir(state_path: Path) -> Path:
    return state_path.parent / "daily"


def legacy_day_payload(
    day: str, *, legacy_dir: Path | None, anchored_file: str | None
) -> dict | None:
    """Pre-envelope chains: raw check file(s) under pilot_data/pilot."""
    if legacy_dir is None:
        return None
    if anchored_file:
        candidate = Path(anchored_file)
        candidate = candidate if candidate.is_absolute() else ROOT / candidate
        if candidate.is_file():
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return None
        return None
    for path in sorted(legacy_dir.glob(f"soak_daily_{day.replace('-', '')}*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if qualifying_payload(payload):
            return payload
        return payload
    return None


def load_daily_evidence(
    evidence_dir: Path,
    *,
    legacy_dir: Path | None = None,
    anchored_files: dict[str, str] | None = None,
) -> dict[str, dict]:
    """date -> check payload, from envelopes and bare check files."""
    out: dict[str, dict] = {}
    if evidence_dir.is_dir():
        for path in sorted(evidence_dir.glob("*.json")):
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            day = doc.get("date_utc") or str(doc.get("payload", {}).get("ts", ""))[:10]
            payload = doc.get("payload") if isinstance(doc.get("payload"), dict) else doc
            if day and isinstance(payload, dict):
                out.setdefault(day, payload)
    if legacy_dir is not None:
        anchored = anchored_files or {}
        for day in anchored or [
            p.name.split("_")[2][:8] for p in legacy_dir.glob("soak_daily_*.json")
        ]:
            key = day if "-" in day else f"{day[:4]}-{day[4:6]}-{day[6:8]}"
            if key in out:
                continue
            payload = legacy_day_payload(
                key, legacy_dir=legacy_dir, anchored_file=anchored.get(key)
            )
            if payload is not None:
                out.setdefault(key, payload)
    return out


def write_state(state_path: Path, state: dict, derived: dict, *, now: datetime) -> None:
    updated = dict(state)
    updated.update(
        {
            "status": derived["status"],
            "qualifying_days": derived["qualifying_days"],
            "failed_days": derived["failed_days"],
            "missing_days": derived["missing_days"],
            "pending_days": derived["pending_days"],
            "supervisor": {
                "version": SUPERVISOR_VERSION,
                "last_run_utc": now.isoformat(),
                "evidence_only": True,
            },
        }
    )
    if derived["status"] == FAILED_STATUS and not updated.get("closed_reason"):
        updated["closed_reason"] = (
            "missing days: " + ", ".join(derived["missing_days"])
            if derived["missing_days"]
            else "failed days: " + ", ".join(derived["failed_days"])
        )
        updated["closed_at_utc"] = now.isoformat()
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_name(state_path.name + ".tmp")
    tmp.write_text(json.dumps(updated, indent=2, sort_keys=False), encoding="utf-8")
    tmp.replace(state_path)


def build_initial_state(*, anchor_ts: str, approval_record: str) -> dict:
    """Chain record derived from the Day-0 evidence timestamp only."""
    anchor = parse_ts(anchor_ts)
    chain = expected_chain_days(anchor_ts)
    return {
        "kind": "p5_continuity_state",
        "status": ACTIVE_STATUS,
        "day0_utc": anchor.strftime("%Y-%m-%d"),
        "day0_anchor_ts_utc": anchor_ts,
        "completion_target_utc": (
            anchor + timedelta(hours=DURATION_HOURS)
        ).isoformat(),
        "duration_hours": DURATION_HOURS,
        "chain_days_utc": chain,
        "qualifying_days": [],
        "pending_days": list(chain),
        "failed_days": [],
        "missing_days": [],
        "rules": {
            "one_formal_check_per_utc_day": True,
            "no_backfill": True,
            "no_reconstruction_of_missing_days": True,
            "no_reuse_of_closed_chain": True,
            "no_auto_restart_on_failure": True,
            "fail_closed_on_any_day_failure": True,
            "round_trip_not_authorized": True,
            "real_trading_not_authorized": True,
            "heartbeat_alone_is_not_p5_evidence": True,
            "verifier_required_before_p5_pass": True,
        },
        "approval": {
            "source": "human instruction 2026-09-12 (P5 New Day-0: APPROVED)",
            "day0": anchor.strftime("%Y-%m-%d"),
            "scope": (
                "P5 continuity soak only; read-only daily checks; no trading "
                "authorization; each mainnet round-trip needs its own approval"
            ),
            "record": approval_record,
        },
        "note": (
            "Chain anchored on the Day-0 daily check evidence timestamp. "
            "Day-0 means 'chain established', never P5 PASS or production ready."
        ),
    }


def run_daily_check(state: dict, *, data_dir: Path, config_dir: str) -> tuple[int, Path | None]:
    """Run the sanctioned read-only daily check; return (exit_code, new file)."""
    pilot_dir = data_dir / "pilot"
    before = {p.name for p in pilot_dir.glob("soak_daily_*.json")}
    proc = subprocess.run(
        [
            sys.executable,
            str(DAILY_CHECK),
            "--config-dir",
            config_dir,
            "--data-dir",
            str(data_dir),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    after = sorted(p for p in pilot_dir.glob("soak_daily_*.json") if p.name not in before)
    return proc.returncode, (after[-1] if after else None)


def write_envelope(
    evidence_dir: Path,
    *,
    day: str,
    now: datetime,
    head_sha: str,
    payload: dict,
    source_file: Path | None,
    check_exit_code: int,
) -> Path:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    envelope = {
        "kind": "p5_daily_evidence_envelope",
        "date_utc": day,
        "checked_at_utc": now.isoformat(),
        "head_sha": head_sha,
        "scope": "p5-continuity-daily-read-only",
        "supervisor_version": SUPERVISOR_VERSION,
        "check_exit_code": check_exit_code,
        "source_evidence_file": str(source_file) if source_file else None,
        "source_evidence_sha256": (
            sha256_file(source_file) if source_file is not None else None
        ),
        "payload": payload,
    }
    envelope["evidence_fingerprint"] = evidence_fingerprint(payload)
    path = evidence_dir / f"{day}.json"
    path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
    return path


def _head_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(ROOT),
            capture_output=True, text=True, timeout=30, check=False,
        )
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P5 CONTINUITY SUPERVISOR ONLY")
    parser.add_argument(
        "command", choices=["status", "init", "run-daily", "watchdog"]
    )
    parser.add_argument(
        "--approval-record",
        default=None,
        help="init only: path of the recorded human approval for this chain",
    )
    parser.add_argument("--state", default=None)
    parser.add_argument("--data-dir", default="pilot_data")
    parser.add_argument("--config-dir", default="config/pilot")
    parser.add_argument("--health", default=None)
    parser.add_argument(
        "--legacy-pilot-evidence",
        default=None,
        help=(
            "pre-envelope chains only: directory holding soak_daily_*.json "
            "(e.g. pilot_data/pilot). Disabled by default."
        ),
    )
    args = parser.parse_args(argv)

    state_path = Path(args.state) if args.state else governance_state_path()

    if args.command == "init":
        # Bootstrap a NEW chain from a recorded approval plus real Day-0
        # evidence. It never fabricates: no evidence file => no chain.
        if state_path.exists():
            print(json.dumps({"action": "REFUSED", "reason": f"{state_path} exists"}))
            return 4
        if not args.approval_record or not Path(args.approval_record).is_file():
            print(
                json.dumps(
                    {
                        "action": "REFUSED",
                        "reason": "an existing --approval-record is required",
                    }
                )
            )
            return 5
        exit_code, source = run_daily_check(
            {}, data_dir=Path(args.data_dir), config_dir=args.config_dir
        )
        if source is None:
            print(
                json.dumps(
                    {
                        "action": "INIT_FAILED",
                        "reason": "no evidence file produced (fail-closed)",
                        "check_exit_code": exit_code,
                    }
                )
            )
            return 1
        payload = json.loads(source.read_text(encoding="utf-8"))
        if not qualifying_payload(payload):
            # A Day-0 check that did not pass must never anchor a chain:
            # refusing is stronger than anchoring a doomed FAIL_CLOSED chain.
            print(
                json.dumps(
                    {
                        "action": "INIT_FAILED",
                        "reason": "Day-0 evidence did not qualify (fail-closed)",
                        "check_exit_code": exit_code,
                    }
                )
            )
            return 1
        anchor_ts = payload.get("ts")
        if not anchor_ts:
            print(json.dumps({"action": "INIT_FAILED", "reason": "evidence has no ts"}))
            return 1
        day = str(anchor_ts)[:10]
        state = build_initial_state(
            anchor_ts=anchor_ts, approval_record=str(args.approval_record)
        )
        evidence_dir = daily_evidence_dir(state_path)
        write_envelope(
            evidence_dir,
            day=day,
            now=utcnow(),
            head_sha=_head_sha(),
            payload=payload,
            source_file=source,
            check_exit_code=exit_code,
        )
        derived = classify_chain(
            state, now=utcnow(), evidence={day: payload}
        )
        write_state(state_path, state, derived, now=utcnow())
        print(
            json.dumps(
                {
                    "action": "DAY0_ESTABLISHED",
                    "state_path": str(state_path),
                    "day0_utc": state["day0_utc"],
                    "anchor_ts": anchor_ts,
                    "completion_target_utc": state["completion_target_utc"],
                    "qualified": qualifying_payload(payload),
                    "status": derived["status"],
                    "qualifying_days": derived["qualifying_days"],
                    "missing_days": derived["missing_days"],
                    "note": "Day-0 established; NOT P5 PASS; NOT production ready",
                },
                sort_keys=True,
            )
        )
        return 0

    if not state_path.is_file():
        print(json.dumps({"error": f"p5 state missing: {state_path}"}, sort_keys=True))
        return 3
    state = json.loads(state_path.read_text(encoding="utf-8"))
    now = utcnow()
    evidence_dir = daily_evidence_dir(state_path)
    evidence = load_daily_evidence(
        evidence_dir,
        legacy_dir=(
            Path(args.legacy_pilot_evidence) if args.legacy_pilot_evidence else None
        ),
        anchored_files=state.get("expected_daily_evidence") or {},
    )
    derived = classify_chain(state, now=now, evidence=evidence)

    if args.command == "status":
        print(json.dumps({"state_path": str(state_path), **derived}, indent=2))
        return 0

    if args.command == "watchdog":
        today = derived["today_utc"]
        today_present = today in evidence
        due = now.replace(hour=DAILY_DUE_HOUR_UTC, minute=0, second=0, microsecond=0)
        stale = False
        applicable = state.get("status") == ACTIVE_STATUS
        reason = "no active chain" if not applicable else "ok"
        if applicable:
            if not today_present and now >= due:
                stale, reason = True, f"today's daily evidence missing after {DAILY_DUE_HOUR_UTC}:00Z"
            if derived["status"] == FAILED_STATUS:
                stale = True
                reason = (
                    "chain FAIL_CLOSED: missing="
                    + ",".join(derived["missing_days"])
                )
        elif state.get("status") == FAILED_STATUS:
            reason = (
                "chain FAIL_CLOSED (no active chain; missing="
                + ",".join(derived["missing_days"])
                + ")"
            )
        health = {
            "kind": "p5_continuity_watchdog",
            "checked_at_utc": now.isoformat(),
            "state_path": str(state_path),
            "chain_status": derived["status"],
            "applicable": applicable,
            "today_evidence_present": today_present,
            "stale": stale,
            "reason": reason,
            "supervisor_version": SUPERVISOR_VERSION,
        }
        health_path = Path(args.health) if args.health else DEFAULT_HEALTH_PATH
        health_path.parent.mkdir(parents=True, exist_ok=True)
        health_path.write_text(json.dumps(health, indent=2), encoding="utf-8")
        print(json.dumps(health, sort_keys=True))
        return 1 if stale else 0

    # run-daily
    action, reason = decide_daily_action(state, now=now)
    if action != RUN_DAILY:
        print(json.dumps({"action": action, "reason": reason}, sort_keys=True))
        return 0 if action in (NO_CHAIN, TERMINAL, ALREADY_DONE) else 1
    today = derived["today_utc"]
    if today in evidence:
        print(json.dumps({"action": ALREADY_DONE, "date_utc": today}, sort_keys=True))
        return 0
    exit_code, source = run_daily_check(
        state, data_dir=Path(args.data_dir), config_dir=args.config_dir
    )
    if source is None:
        # Fail closed: no evidence file means the day is not proven.
        print(
            json.dumps(
                {
                    "action": "DAILY_CHECK_FAILED",
                    "date_utc": today,
                    "check_exit_code": exit_code,
                    "reason": "no evidence file produced",
                },
                sort_keys=True,
            )
        )
        return 1
    payload = json.loads(source.read_text(encoding="utf-8"))
    write_envelope(
        evidence_dir,
        day=today,
        now=utcnow(),
        head_sha=_head_sha(),
        payload=payload,
        source_file=source,
        check_exit_code=exit_code,
    )
    evidence[today] = payload
    derived = classify_chain(state, now=utcnow(), evidence=evidence)
    write_state(state_path, state, derived, now=utcnow())
    print(
        json.dumps(
            {
                "action": "DAILY_CHECK_RECORDED",
                "date_utc": today,
                "check_exit_code": exit_code,
                "qualified": qualifying_payload(payload),
                "chain_status": derived["status"],
                "qualifying_days": derived["qualifying_days"],
                "missing_days": derived["missing_days"],
            },
            sort_keys=True,
        )
    )
    return 0 if derived["status"] != FAILED_STATUS else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Native Soak Health Score (ops-only) — start 100, deduct for failures."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .paths import DRILL_DIR, OPS_DIR, ensure_ops_dirs
from .soak_calendar import (
    DRILL_DAYS,
    SOAK_DAY14_LOCAL,
    TZ_SHANGHAI,
    soak_day_number,
)

HEALTH_SCORE_PATH = OPS_DIR / "health-score.json"

# Deduction model (from 100)
PENALTY_RECOVERY_FAIL = 40
PENALTY_POSITION_MISMATCH = 30
PENALTY_EMERGENCY = 30
PENALTY_RUNTIME_ERROR = 20
PENALTY_INCIDENT_EACH = 2
PENALTY_INCIDENT_CAP = 10
PENALTY_DRILL_FAIL = 20

DRILL_CLOCK = "09:45"  # matches Windows scheduled tasks


@dataclass
class HealthScoreResult:
    as_of: str
    soak_day: int
    day_progress: str
    score: int
    status: str  # GREEN | YELLOW | RED
    human_action: str  # NO | CHECK | ACTION REQUIRED
    human_action_required: bool
    next_milestone: str
    next_milestones: list[dict[str, str]] = field(default_factory=list)
    deductions: dict[str, int] = field(default_factory=dict)
    components: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def next_milestones(now: datetime | None = None) -> list[dict[str, str]]:
    """Upcoming ops milestones for dashboard push (no tech paths)."""
    now = now or datetime.now(TZ_SHANGHAI).replace(tzinfo=None)
    today = now.date()
    out: list[dict[str, str]] = []
    for day_n, d in sorted(DRILL_DAYS.items()):
        if today <= d:
            when = f"{d.isoformat()} {DRILL_CLOCK}"
            label = f"Day{day_n} Restart Drill"
            if today == d:
                label = f"{label}（今天）"
            out.append({"title": label, "when": when})
    day14 = SOAK_DAY14_LOCAL.date()
    if today <= day14:
        out.append(
            {
                "title": "Day14 Operational Review",
                "when": day14.isoformat(),
            }
        )
    return out


def next_milestone(now: datetime | None = None) -> str:
    """Single next ops milestone for Feishu (one line)."""
    items = next_milestones(now=now)
    if not items:
        return "Day14 Operational Review (due)"
    first = items[0]
    title = str(first.get("title") or "").replace("（今天）", "")
    when = str(first.get("when") or "").split()[0]
    if when:
        return f"{title} ({when})"
    return title


def _status_from_score(score: int) -> str:
    if score >= 90:
        return "GREEN"
    if score >= 70:
        return "YELLOW"
    return "RED"


def _human_action(
    *,
    score: int,
    status: str,
    overall_verdict: str,
    opens_blocked: bool,
    recovery_ok: bool,
    position_match: bool,
    emergency_ok: bool,
    drill_fail: bool,
    incidents_new: int = 0,
) -> str:
    v = str(overall_verdict).upper()
    if (
        not recovery_ok
        or not position_match
        or not emergency_ok
        or opens_blocked
        or drill_fail
        or v in {"BLOCKED", "INCIDENT", "ERROR"}
        or score < 70
    ):
        return "ACTION REQUIRED"
    if status == "YELLOW" or v == "WARNING" or score < 100 or incidents_new > 0:
        return "CHECK"
    return "NO"


def compute_health_score(
    *,
    recovery_verdict: str,
    opens_blocked: bool,
    position_match: bool,
    oms_orders: int = 0,
    fills: int = 0,
    live_alpha: int = 0,
    database_ok: bool = True,
    eval_db_ok: bool = True,
    emergency_status: str = "CLEAR",
    capital_status: str = "OK",
    incidents_new: int = 0,
    overall_verdict: str = "PASS",
    drill_results: list[dict[str, Any]] | None = None,
    soak_day: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Score starts at 100; apply ops deduction rules only."""
    _ = (oms_orders, fills, live_alpha, capital_status)  # metrics not in deduction model
    day = soak_day if soak_day is not None else soak_day_number(now)
    drills = drill_results if drill_results is not None else []

    recovery_ok = str(recovery_verdict).upper() == "PASS" and not opens_blocked
    emergency_ok = str(emergency_status).upper() in {"CLEAR", "UNKNOWN"}
    runtime_ok = bool(database_ok) and bool(eval_db_ok)
    # Drill reflects the *latest* restart-drill outcome, not any historical failure:
    # a failed drill that has since been re-run to PASS must not keep deducting.
    ordered = sorted(
        drills,
        key=lambda d: (str(d.get("ts") or ""), str(d.get("name") or "")),
    )
    latest_drill = ordered[-1] if ordered else {}
    drill_fail = str(latest_drill.get("verdict", "")).upper() == "FAIL"
    n_inc = max(0, int(incidents_new or 0))
    incident_penalty = min(PENALTY_INCIDENT_CAP, n_inc * PENALTY_INCIDENT_EACH)

    deductions = {
        "recovery_fail": 0 if recovery_ok else -PENALTY_RECOVERY_FAIL,
        "position_mismatch": 0 if position_match else -PENALTY_POSITION_MISMATCH,
        "emergency": 0 if emergency_ok else -PENALTY_EMERGENCY,
        "runtime_error": 0 if runtime_ok else -PENALTY_RUNTIME_ERROR,
        "incident": -incident_penalty,
        "restart_drill_fail": -PENALTY_DRILL_FAIL if drill_fail else 0,
    }
    score = max(0, min(100, 100 + sum(deductions.values())))
    status = _status_from_score(score)
    # Hard failures always RED regardless of remaining score math edge cases
    if not recovery_ok or not position_match or not emergency_ok or opens_blocked:
        status = "RED"
        score = min(score, 69)

    action = _human_action(
        score=score,
        status=status,
        overall_verdict=overall_verdict,
        opens_blocked=opens_blocked,
        recovery_ok=recovery_ok,
        position_match=position_match,
        emergency_ok=emergency_ok,
        drill_fail=drill_fail,
        incidents_new=n_inc,
    )
    milestones = next_milestones(now=now)
    notes: list[str] = []
    if str(capital_status).upper() == "INFO":
        notes.append("testnet capital INFO ignored in score")

    # Keep components alias for older consumers (positive remaining weight view)
    components = {k: float(abs(v)) for k, v in deductions.items() if v < 0}
    if not components:
        components = {"healthy": 100.0}

    result = HealthScoreResult(
        as_of=datetime.now().isoformat(timespec="seconds"),
        soak_day=day,
        day_progress=f"Day {day} / 14",
        score=score,
        status=status,
        human_action=action,
        human_action_required=action == "ACTION REQUIRED",
        next_milestone=next_milestone(now=now),
        next_milestones=milestones,
        deductions=deductions,
        components=components,
        notes=notes,
    )
    return result.as_dict()


def load_drill_results(drill_dir: Path | None = None) -> list[dict[str, Any]]:
    root = drill_dir or DRILL_DIR
    if not root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(root.glob("restart-drill-*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append(
            {
                "name": p.name,
                "path": str(p),
                "verdict": data.get("verdict"),
                "soak_day": data.get("soak_day"),
                "ts": data.get("ts"),
            }
        )
    # Oldest first (filename day-prefix sorting is not chronological across day numbers).
    out.sort(key=lambda d: (str(d.get("ts") or ""), d["name"]))
    return out


def compute_from_report(
    report: dict[str, Any],
    *,
    drill_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    m = report.get("metrics") or {}
    h = report.get("health") or {}
    r = report.get("recovery") or {}
    return compute_health_score(
        recovery_verdict=str(r.get("verdict") or report.get("verdict") or "ERROR"),
        opens_blocked=bool(r.get("opens_blocked", True)),
        position_match=bool(report.get("position_match")),
        oms_orders=int(m.get("oms_orders") or 0),
        fills=int(m.get("fills") or 0),
        live_alpha=int(m.get("live_alpha") or 0),
        database_ok=bool(h.get("database_ok")),
        eval_db_ok=bool(h.get("eval_db_ok", True)),
        emergency_status=str(h.get("emergency_status") or "UNKNOWN"),
        capital_status=str(h.get("capital_status") or "UNKNOWN"),
        incidents_new=len(report.get("incidents") or []),
        overall_verdict=str(report.get("verdict") or "WARNING"),
        drill_results=drill_results if drill_results is not None else load_drill_results(),
        soak_day=int(report.get("soak_day") or soak_day_number()),
    )


def write_health_score(score: dict[str, Any], path: Path | None = None) -> Path:
    ensure_ops_dirs()
    out = path or HEALTH_SCORE_PATH
    out.write_text(json.dumps(score, indent=2, ensure_ascii=False), encoding="utf-8")
    stamp = date.today().isoformat()
    snap = OPS_DIR / f"health-score-{stamp}.json"
    snap.write_text(json.dumps(score, indent=2, ensure_ascii=False), encoding="utf-8")
    return out

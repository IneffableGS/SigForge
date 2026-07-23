"""Day14 Operational Review aggregation (read-only ops stats)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import DAILY_DIR, DRILL_DIR, OPS_DIR, ensure_ops_dirs
from .soak_calendar import continuous_running_days


def _load_daily_reports(daily_dir: Path) -> list[dict[str, Any]]:
    if not daily_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(daily_dir.glob("daily-report-*.json")):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def _load_drills(drill_dir: Path) -> list[dict[str, Any]]:
    if not drill_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(drill_dir.glob("restart-drill-*.json")):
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
                "as_of": data.get("as_of") or data.get("generated_at"),
            }
        )
    return out


def _position_match_rate(dailies: list[dict[str, Any]]) -> float | None:
    if not dailies:
        return None
    scored = [d for d in dailies if "position_match" in d]
    if not scored:
        return None
    ok = sum(1 for d in scored if d.get("position_match") is True)
    return round(ok / len(scored), 4)


def aggregate_day14_review(
    *,
    daily_dir: Path | None = None,
    drill_dir: Path | None = None,
    uptime_days: int | None = None,
    recovery_pass_rate: float | None = None,
    fill_success_rate: float | None = None,
    incident_count: int | None = None,
) -> dict[str, Any]:
    """Aggregate soak ops evidence for Day14 Operational Review.

    Does not touch trading logic — stats only.
    """
    ddir = daily_dir or DAILY_DIR
    xdir = drill_dir or DRILL_DIR
    dailies = _load_daily_reports(ddir)
    drills = _load_drills(xdir)

    # Prefer explicit overrides (from live metrics); else last daily metrics
    last_m: dict[str, Any] = {}
    if dailies:
        last_m = dailies[-1].get("metrics") or {}

    uptime = uptime_days if uptime_days is not None else continuous_running_days()
    rpr = (
        recovery_pass_rate
        if recovery_pass_rate is not None
        else last_m.get("recovery_pass_rate")
    )
    fsr = (
        fill_success_rate
        if fill_success_rate is not None
        else last_m.get("fill_success_rate")
    )
    incidents = (
        incident_count
        if incident_count is not None
        else last_m.get("incident_count")
    )
    pmr = _position_match_rate(dailies)

    drill_pass = sum(1 for d in drills if str(d.get("verdict", "")).upper() == "PASS")
    drill_fail = sum(1 for d in drills if str(d.get("verdict", "")).upper() == "FAIL")

    summary = {
        "daily_reports": len(dailies),
        "drill_pass": drill_pass,
        "drill_fail": drill_fail,
        "drill_total": len(drills),
        "position_match_samples": sum(1 for d in dailies if "position_match" in d),
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "read_only": True,
        "trading_coupled": False,
        "uptime_days": uptime,
        "recovery_pass_rate": rpr,
        "position_match_rate": pmr,
        "fill_success_rate": fsr,
        "incident_count": incidents,
        "restart_drill_results": drills,
        "summary": summary,
    }


def write_day14_aggregate(agg: dict[str, Any], path: Path | None = None) -> Path:
    ensure_ops_dirs()
    out = path or (OPS_DIR / "day14-aggregate.json")
    out.write_text(json.dumps(agg, indent=2, ensure_ascii=False), encoding="utf-8")
    return out

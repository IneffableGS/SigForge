"""Read-only metrics from soak SQLite + recovery reports."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .paths import EVAL_DB, METRICS_DIR, OPS_DIR, SIGFORGE_DB, ensure_ops_dirs
from .soak_calendar import continuous_running_days, soak_day_number


@dataclass
class SoakMetrics:
    as_of: str
    soak_day: int
    continuous_running_days: int
    oms_orders: int = 0
    fills: int = 0
    live_alpha: int = 0
    open_positions: int = 0
    today_fills: int = 0
    today_live_alpha: int = 0
    today_oms_orders: int = 0
    recovery_attempts: int = 0
    recovery_pass: int = 0
    recovery_blocked: int = 0
    recovery_error: int = 0
    mismatch_reports: int = 0
    restart_count: int = 0
    incident_count: int = 0
    trade_success_rate: float | None = None
    fill_success_rate: float | None = None
    recovery_pass_rate: float | None = None
    positions: list[dict[str, Any]] = field(default_factory=list)
    latest_recovery: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _scalar(db: Path, sql: str, args: tuple = ()) -> int:
    if not db.is_file():
        return 0
    with sqlite3.connect(db) as conn:
        row = conn.execute(sql, args).fetchone()
        return int(row[0] if row else 0)


def _rows(db: Path, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    if not db.is_file():
        return []
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _day_prefix(d: date | None = None) -> str:
    d = d or date.today()
    return d.isoformat()


def collect_recovery_stats(*, since_iso: str | None = None) -> dict[str, Any]:
    """Count recovery reports in the Soak window (default: since Soak Day0 UTC)."""
    reports = sorted(OPS_DIR.glob("recovery-report-*.json")) if OPS_DIR.is_dir() else []
    attempts = pass_n = blocked = error = mismatch = 0
    latest: dict[str, Any] | None = None
    # Soak Day0 = 2026-07-22 23:29:14 CST = 2026-07-22 15:29:14 UTC
    cutoff = since_iso or "2026-07-22T15:29:14"
    for path in reports:
        try:
            rep = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        ts = str(rep.get("ts") or "")
        if ts and ts[:19] < cutoff[:19]:
            continue
        if not ts:
            # filename recovery-report-YYYYMMDDTHHMMSSZ.json
            stem = path.stem.replace("recovery-report-", "")
            if stem < "20260722T152914Z":
                continue
        attempts += 1
        verdict = str(rep.get("verdict", "")).upper()
        if verdict == "PASS":
            pass_n += 1
        elif verdict == "BLOCKED":
            blocked += 1
        else:
            error += 1
        for sym in rep.get("symbols") or []:
            if sym.get("matched") is False:
                mismatch += 1
                break
        latest = {**rep, "report_path": str(path)}
    rate = (pass_n / attempts) if attempts else None
    return {
        "attempts": attempts,
        "pass": pass_n,
        "blocked": blocked,
        "error": error,
        "mismatch_reports": mismatch,
        "pass_rate": rate,
        "latest": latest,
    }


def count_incidents(incident_log: Path) -> int:
    if not incident_log.is_file():
        return 0
    text = incident_log.read_text(encoding="utf-8", errors="replace")
    return sum(1 for line in text.splitlines() if line.startswith("### INC-"))


def count_restarts() -> int:
    """Count restart drill reports + optional restart markers."""
    ensure_ops_dirs()
    drills = list((OPS_DIR / "drills").glob("restart-drill-*.json"))
    markers = list(OPS_DIR.glob("restart-marker-*.json"))
    return len(drills) + len(markers)


def collect_metrics(*, incident_log: Path | None = None) -> SoakMetrics:
    from .paths import INCIDENT_LOG

    incident_log = incident_log or INCIDENT_LOG
    day_prefix = _day_prefix()
    rec = collect_recovery_stats()
    oms = _scalar(SIGFORGE_DB, "SELECT COUNT(*) FROM oms_orders")
    fills = _scalar(SIGFORGE_DB, "SELECT COUNT(*) FROM execution_fills")
    live = _scalar(EVAL_DB, "SELECT COUNT(*) FROM evaluation_entries WHERE kind='live_alpha'")
    open_pos = _scalar(SIGFORGE_DB, "SELECT COUNT(*) FROM positions WHERE status='open'")
    today_fills = _scalar(
        SIGFORGE_DB,
        "SELECT COUNT(*) FROM execution_fills WHERE filled_at LIKE ?",
        (f"{day_prefix}%",),
    )
    today_live = _scalar(
        EVAL_DB,
        "SELECT COUNT(*) FROM evaluation_entries WHERE kind='live_alpha' AND created_at LIKE ?",
        (f"{day_prefix}%",),
    )
    today_oms = _scalar(
        SIGFORGE_DB,
        "SELECT COUNT(*) FROM oms_orders WHERE updated_at LIKE ?",
        (f"{day_prefix}%",),
    )
    positions = _rows(
        SIGFORGE_DB,
        "SELECT symbol, side, size, entry_price, status FROM positions WHERE status='open'",
    )
    trade_rate = (fills / oms) if oms else None
    fill_rate = trade_rate  # filled oms_orders ≈ fills in soak profile
    return SoakMetrics(
        as_of=datetime.now().isoformat(timespec="seconds"),
        soak_day=soak_day_number(),
        continuous_running_days=continuous_running_days(),
        oms_orders=oms,
        fills=fills,
        live_alpha=live,
        open_positions=open_pos,
        today_fills=today_fills,
        today_live_alpha=today_live,
        today_oms_orders=today_oms,
        recovery_attempts=rec["attempts"],
        recovery_pass=rec["pass"],
        recovery_blocked=rec["blocked"],
        recovery_error=rec["error"],
        mismatch_reports=rec["mismatch_reports"],
        restart_count=count_restarts(),
        incident_count=count_incidents(incident_log),
        trade_success_rate=trade_rate,
        fill_success_rate=fill_rate,
        recovery_pass_rate=rec["pass_rate"],
        positions=positions,
        latest_recovery=rec["latest"],
    )


def append_metrics_history(metrics: SoakMetrics) -> Path:
    ensure_ops_dirs()
    path = METRICS_DIR / "metrics.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(metrics.as_dict(), ensure_ascii=False) + "\n")
    snap = METRICS_DIR / f"metrics-{date.today().isoformat()}.json"
    snap.write_text(json.dumps(metrics.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return snap

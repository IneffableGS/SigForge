"""Read-only Soak Dashboard summary (no trading pipeline coupling)."""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from sigforge.ops.status import OperationalStatus, feishu_color, normalize_status

from .health_probe import probe_health
from .metrics_collector import collect_metrics
from .paths import DAILY_DIR, OPS_DIR, ensure_ops_dirs
from .report_render import _notify_view, render_notify_body
from .soak_calendar import soak_day_number

DASHBOARD_JSON = OPS_DIR / "dashboard.json"
DASHBOARD_MD = OPS_DIR / "dashboard.md"
DASHBOARD_HTML = OPS_DIR / "dashboard.html"

# Dashboard CSS accents — keyed by OperationalStatus only
_DASH_ACCENT: dict[OperationalStatus, str] = {
    OperationalStatus.PASS: "#15803d",
    OperationalStatus.INFO: "#2563eb",
    OperationalStatus.WARNING: "#c2410c",
    OperationalStatus.BLOCKED: "#b91c1c",
    OperationalStatus.ERROR: "#b91c1c",
}


def _latest_daily_report() -> dict[str, Any] | None:
    files = sorted(DAILY_DIR.glob("daily-report-*.json"), reverse=True)
    if not files:
        return None
    try:
        return json.loads(files[0].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_dashboard(*, report: dict[str, Any] | None = None) -> dict[str, Any]:
    """Assemble a read-only soak summary from metrics + health (+ optional daily report)."""
    ensure_ops_dirs()
    daily = report or _latest_daily_report() or {}
    metrics = daily.get("metrics") or collect_metrics().as_dict()
    health = daily.get("health") or probe_health().as_dict()
    recovery = daily.get("recovery") or metrics.get("latest_recovery") or {}
    hs = daily.get("health_score") or {}

    day = int(daily.get("soak_day") or metrics.get("soak_day") or soak_day_number())
    pass_rate = metrics.get("recovery_pass_rate")
    if pass_rate is None:
        attempts = int(metrics.get("recovery_attempts") or 0)
        passed = int(metrics.get("recovery_pass") or 0)
        pass_rate = (passed / attempts) if attempts else None

    matched = daily.get("position_match")
    if matched is None:
        symbols = recovery.get("symbols") or []
        matched = all(bool(s.get("matched")) for s in symbols) if symbols else None

    view = _notify_view(daily) if daily else {}
    overall = normalize_status(
        hs.get("status") or daily.get("verdict") or view.get("overall") or "PASS"
    )

    return {
        "as_of": datetime.now().isoformat(timespec="seconds"),
        "read_only": True,
        "trading_coupled": False,
        "soak_day": day,
        "soak_total_days": 14,
        "day_label": f"Day {day} / 14",
        "overall_verdict": overall.value,
        "health_score": hs.get("score"),
        "health_status": overall.value,
        "human_action": hs.get("human_action") or view.get("human_action"),
        "human_action_required": hs.get("human_action_required"),
        "next_milestone": hs.get("next_milestone") or daily.get("next_milestone"),
        "next_milestones": hs.get("next_milestones") or [],
        "push_view": {
            k: (v.value if isinstance(v, OperationalStatus) else v) for k, v in view.items()
        }
        if view
        else {},
        "recovery_pass_rate": pass_rate,
        "position_match": matched,
        "trade_count": metrics.get("oms_orders"),
        "fill_count": metrics.get("fills"),
        "live_alpha_count": metrics.get("live_alpha"),
        "incident_count": metrics.get("incident_count"),
        "restart_count": metrics.get("restart_count"),
        # Technical detail kept in JSON for ops files — not for Feishu push
        "current_exposure_usdt": health.get("exposure_usdt"),
        "capital_status": normalize_status(health.get("capital_status") or "PASS").value,
        "capital_note": health.get("capital_note"),
        "live_thin_max_usdt": health.get("capital_max_usdt"),
        "emergency_status": _emergency_display(health.get("emergency_status")),
        "opens_blocked": recovery.get("opens_blocked"),
        "recovery_state": recovery.get("recovery_state"),
        "recovery_verdict": recovery.get("verdict"),
        "source_daily": daily.get("date"),
        "feishu_color": feishu_color(overall),
    }


def _emergency_display(raw: Any) -> str:
    """Map raw emergency token to OperationalStatus for dashboard display."""
    from sigforge.ops.status import map_emergency_status

    return map_emergency_status(raw).value


def render_dashboard_markdown(dash: dict[str, Any], *, report: dict[str, Any] | None = None) -> str:
    body = render_notify_body(
        report
        or {
            "health_score": {
                "score": dash.get("health_score"),
                "status": dash.get("health_status"),
                "human_action": dash.get("human_action"),
                "day_progress": dash.get("day_label"),
                "next_milestones": dash.get("next_milestones"),
            },
            "soak_day": dash.get("soak_day"),
            "verdict": dash.get("overall_verdict"),
            "position_match": dash.get("position_match"),
            "metrics": {
                "oms_orders": dash.get("trade_count"),
                "fills": dash.get("fill_count"),
                "live_alpha": dash.get("live_alpha_count"),
                "restart_count": dash.get("restart_count"),
            },
            "health": {
                "database_ok": True,
                "emergency_status": dash.get("emergency_status"),
                "capital_status": dash.get("capital_status"),
                "exposure_usdt": dash.get("current_exposure_usdt"),
                "capital_max_usdt": dash.get("live_thin_max_usdt"),
            },
            "recovery": {
                "verdict": dash.get("recovery_verdict"),
                "opens_blocked": dash.get("opens_blocked"),
                "recovery_state": dash.get("recovery_state"),
            },
            "incidents": [],
        }
    )
    tech = [
        "",
        "## 本地详情（不进飞书）",
        f"- as_of: `{dash.get('as_of')}`",
        f"- exposure_usdt: {dash.get('current_exposure_usdt')}",
        f"- live_thin_max: {dash.get('live_thin_max_usdt')}",
        f"- capital_note: {dash.get('capital_note')}",
        f"- recovery_state: {dash.get('recovery_state')}",
        f"- historical_incident_count: {dash.get('incident_count')}",
        "",
    ]
    return body + "\n".join(tech)


def render_dashboard_html(dash: dict[str, Any], *, report: dict[str, Any] | None = None) -> str:
    if report:
        body = render_notify_body(report)
    else:
        body = render_dashboard_markdown(dash).split("## 本地详情")[0]
    status = normalize_status(dash.get("health_status") or "PASS")
    accent = _DASH_ACCENT[status]
    safe = html.escape(body)
    tech_rows = [
        ("as_of", dash.get("as_of")),
        ("exposure_usdt", dash.get("current_exposure_usdt")),
        ("live_thin_max_usdt", dash.get("live_thin_max_usdt")),
        ("capital_note", dash.get("capital_note")),
        ("recovery_state", dash.get("recovery_state")),
        ("opens_blocked", dash.get("opens_blocked")),
        ("historical_incident_count", dash.get("incident_count")),
    ]
    tech_tr = "\n".join(
        f"<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>"
        for k, v in tech_rows
    )
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Native Soak Dashboard — {html.escape(str(dash.get("day_label")))}</title>
<style>
body {{ font-family: ui-sans-serif, system-ui, sans-serif; margin: 0; color: #0f172a; background: #f8fafc; }}
.wrap {{ max-width: 420px; margin: 0 auto; padding: 1rem 1rem 2rem; }}
.banner {{ background: {accent}; color: #fff; border-radius: 12px; padding: 0.85rem 1rem; font-weight: 700; }}
pre {{ white-space: pre-wrap; word-break: break-word; background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 1rem; font-size: 0.95rem; line-height: 1.45; margin: 1rem 0; }}
details {{ margin-top: 1rem; background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 0.75rem 1rem; }}
summary {{ cursor: pointer; font-weight: 600; color: #475569; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 0.75rem; font-size: 0.85rem; }}
th, td {{ border-top: 1px solid #e2e8f0; padding: 0.4rem 0.2rem; text-align: left; vertical-align: top; }}
th {{ color: #64748b; width: 42%; font-weight: 600; }}
.meta {{ color: #94a3b8; font-size: 0.8rem; margin-top: 0.75rem; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="banner">{html.escape(str(dash.get("day_label")))} · {html.escape(status.value)}</div>
  <pre>{safe}</pre>
  <details>
    <summary>本地技术详情（不推飞书）</summary>
    <table>{tech_tr}</table>
  </details>
  <p class="meta">Read-only · Code Freeze · not coupled to trading flow</p>
</div>
</body>
</html>
"""


def write_dashboard(*, report: dict[str, Any] | None = None) -> dict[str, Path]:
    dash = build_dashboard(report=report)
    ensure_ops_dirs()
    DASHBOARD_JSON.write_text(json.dumps(dash, indent=2, ensure_ascii=False), encoding="utf-8")
    DASHBOARD_MD.write_text(render_dashboard_markdown(dash, report=report), encoding="utf-8")
    DASHBOARD_HTML.write_text(render_dashboard_html(dash, report=report), encoding="utf-8")
    return {"json": DASHBOARD_JSON, "md": DASHBOARD_MD, "html": DASHBOARD_HTML}

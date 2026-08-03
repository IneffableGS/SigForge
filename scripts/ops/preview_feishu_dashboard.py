#!/usr/bin/env python3
"""One-shot: refresh soak push artifacts + send Feishu dashboard preview."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sigforge.core.config.bootstrap import bootstrap_env  # noqa: E402

bootstrap_env(env_file=ROOT / ".env")

from tools.ops.notify import OpsNotifier  # noqa: E402
from tools.ops.dashboard import write_dashboard  # noqa: E402
from tools.ops.health_probe import probe_health  # noqa: E402
from tools.ops.health_score import (  # noqa: E402
    compute_from_report,
    load_drill_results,
    write_health_score,
)
from tools.ops.metrics_collector import collect_metrics  # noqa: E402
from tools.ops.paths import DAILY_DIR  # noqa: E402
from tools.ops.report_render import (  # noqa: E402
    decide_verdict,
    render_daily_markdown,
    render_feishu_card,
    render_notify_body,
)
from tools.ops.soak_calendar import days_to_day14, is_drill_day, soak_day_number  # noqa: E402


def main() -> int:
    m = collect_metrics()
    h = probe_health(probe_binance=True)
    rec = m.latest_recovery or {}
    symbols = rec.get("symbols") or []
    matched = all(bool(s.get("matched")) for s in symbols) if symbols else True
    opens_blocked = bool(rec.get("opens_blocked"))
    rv = str(rec.get("verdict") or "PASS")
    verdict = decide_verdict(
        recovery_verdict=rv,
        opens_blocked=opens_blocked,
        matched=matched,
        health_ok=h.ok,
        capital_status=h.capital_status,
        incidents_new=0,
    )
    report = {
        "date": date.today().isoformat(),
        "soak_day": soak_day_number(),
        "days_to_day14": days_to_day14(),
        "drill_day": is_drill_day(),
        "verdict": verdict,
        "position_match": matched,
        "incidents": [],
        "recovery": {
            "exit_code": 0,
            "verdict": rv,
            "opens_blocked": opens_blocked,
            "recovery_state": rec.get("recovery_state"),
            "report_path": rec.get("report_path"),
            "symbols": symbols,
            "last_alert": rec.get("last_alert"),
        },
        "metrics": m.as_dict(),
        "health": h.as_dict(),
        "restart_summary": {
            "restart_count": m.restart_count,
            "planned_drill_today": is_drill_day(),
        },
        "suggested_action": "继续观察即可。",
    }
    hs = compute_from_report(report, drill_results=load_drill_results())
    report["health_score"] = hs
    report["human_action"] = hs.get("human_action")
    report["human_action_required"] = hs.get("human_action_required")
    report["next_milestone"] = hs.get("next_milestone")
    write_health_score(hs)
    stamp = date.today().isoformat()
    jp = DAILY_DIR / f"daily-report-{stamp}.json"
    jp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    (DAILY_DIR / f"daily-report-{stamp}.md").write_text(
        render_daily_markdown(report), encoding="utf-8"
    )
    write_dashboard(report=report)
    body = render_notify_body(report)
    print(body)
    print("---")
    print(f"score={hs['score']} action={hs['human_action']} status={hs['status']}")
    title = f"Native Soak Day{report['soak_day']} · {hs['status']} · dashboard preview"
    res = OpsNotifier().send(title=title, body=body, card=render_feishu_card(report))
    print(f"notify_ok={res.ok} msg_type={res.channels[0].get('msg_type')}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

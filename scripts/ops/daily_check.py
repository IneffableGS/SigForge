#!/usr/bin/env python3
"""Native Soak Daily Auto Check — recovery + metrics + report + notify.

Does not modify trading core. Invokes CLI recovery as subprocess only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sigforge.core.subproc import no_window_creation_flags  # noqa: E402

from tools.ops.notify import OpsNotifier  # noqa: E402
from tools.ops.health_probe import probe_health  # noqa: E402
from tools.ops.incident_collector import (  # noqa: E402
    append_incident,
    maybe_incident_from_recovery,
)
from tools.ops.metrics_collector import append_metrics_history, collect_metrics  # noqa: E402
from tools.ops.paths import CONFIG_DIR, DAILY_DIR, DATA_DIR, ensure_ops_dirs  # noqa: E402
from tools.ops.report_render import (  # noqa: E402
    decide_verdict,
    render_daily_markdown,
    render_feishu_card,
    render_notify_body,
)
from tools.ops.soak_calendar import days_to_day14, is_drill_day, soak_day_number  # noqa: E402


def _bootstrap_env() -> None:
    try:
        from sigforge.core.config.bootstrap import bootstrap_env

        bootstrap_env(env_file=ROOT / ".env")
    except Exception:
        pass


def run_native_recovery() -> tuple[int, dict]:
    cmd = [
        sys.executable,
        "-m",
        "sigforge.cli.main",
        "admin",
        "native-recovery",
        "--mode",
        "demo",
        "--config-dir",
        str(CONFIG_DIR),
        "--data-dir",
        str(DATA_DIR),
        "--all-symbols",
        "--json",
    ]
    # Prefer installed entry point if available
    try:
        proc = subprocess.run(
            [
                "sig-forge",
                "admin",
                "native-recovery",
                "--mode",
                "demo",
                "--config-dir",
                str(CONFIG_DIR),
                "--data-dir",
                str(DATA_DIR),
                "--all-symbols",
                "--json",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            creationflags=no_window_creation_flags(),
        )
    except FileNotFoundError:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            creationflags=no_window_creation_flags(),
        )
    report: dict = {}
    out = (proc.stdout or "").strip()
    # JSON may be preceded by log lines — find last {...}
    if out:
        start = out.find("{")
        end = out.rfind("}")
        if start >= 0 and end > start:
            try:
                report = json.loads(out[start : end + 1])
            except json.JSONDecodeError:
                report = {"verdict": "ERROR", "reason": "unparseable_json", "raw": out[-2000:]}
        else:
            report = {"verdict": "ERROR", "reason": "no_json", "raw": out[-2000:]}
    else:
        report = {
            "verdict": "ERROR",
            "reason": "empty_stdout",
            "stderr": (proc.stderr or "")[-2000:],
        }
    report["exit_code"] = proc.returncode
    return proc.returncode, report


def suggested_action(verdict: str, recovery: dict) -> str:
    if verdict == "PASS":
        return "继续 Soak 观察；不修改代码。（Continue soak observation. No code changes.）"
    if verdict == "BLOCKED":
        return (
            "禁止改 OMS。请人工核对并平掉 Binance Testnet 期货孤儿仓，"
            "然后重跑 native-recovery --all-symbols。"
            "（Do NOT edit OMS; reconcile venue futures, then re-run recovery.）"
        )
    if verdict == "INCIDENT":
        return (
            "查看 Incident Log；优先运营处置。"
            "仅当 Soak 无法继续时才考虑 Critical Bug Fix。"
            "（See Incident Log; Critical Fix only if soak cannot continue.）"
        )
    return (
        "排查运行时告警；capital INFO（live thin 参考值）可忽略；保持 Code Freeze。"
        "（Investigate runtime alerts; capital INFO is non-blocking on soak.）"
    )


def build_report(
    *,
    exit_code: int,
    recovery: dict,
    metrics,
    health,
    incidents: list[dict],
) -> dict:
    symbols = recovery.get("symbols") or []
    matched = all(s.get("matched", True) for s in symbols) if symbols else (
        str(recovery.get("verdict", "")).upper() == "PASS"
    )
    opens_blocked = bool(recovery.get("opens_blocked", True))
    rv = str(recovery.get("verdict", "ERROR"))
    verdict = decide_verdict(
        recovery_verdict=rv,
        opens_blocked=opens_blocked,
        matched=matched,
        health_ok=health.ok,
        capital_status=health.capital_status,
        incidents_new=len(incidents),
    )
    if exit_code not in (0, 2) and rv == "PASS":
        # inconsistent
        verdict = "WARNING"
    day_n = soak_day_number()
    return {
        "date": date.today().isoformat(),
        "soak_day": day_n,
        "days_to_day14": days_to_day14(),
        "drill_day": is_drill_day(),
        "verdict": verdict,
        "position_match": matched,
        "recovery": {
            "exit_code": exit_code,
            "verdict": rv,
            "opens_blocked": opens_blocked,
            "recovery_state": recovery.get("recovery_state"),
            "report_path": recovery.get("report_path"),
            "symbols": symbols,
            "last_alert": recovery.get("last_alert"),
        },
        "metrics": metrics.as_dict(),
        "health": health.as_dict(),
        "incidents": incidents,
        "restart_summary": {"restart_count": metrics.restart_count, "planned_drill_today": is_drill_day()},
        "suggested_action": suggested_action(verdict, recovery),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Native Soak daily auto check")
    parser.add_argument("--skip-recovery", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--json-stdout", action="store_true")
    args = parser.parse_args()

    _bootstrap_env()
    ensure_ops_dirs()

    if args.skip_recovery:
        exit_code, recovery = 0, {
            "verdict": "PASS",
            "opens_blocked": False,
            "recovery_state": "synced",
            "symbols": [],
            "report_path": "(skipped)",
        }
        # Prefer last real recovery snapshot for position evidence (ops maturity).
        try:
            preview = collect_metrics()
            latest = preview.latest_recovery or {}
            if latest.get("symbols"):
                recovery = {
                    "verdict": latest.get("verdict") or "PASS",
                    "opens_blocked": bool(latest.get("opens_blocked", False)),
                    "recovery_state": latest.get("recovery_state") or "synced",
                    "symbols": latest.get("symbols") or [],
                    "report_path": latest.get("report_path") or "(skipped-using-latest)",
                    "last_alert": latest.get("last_alert"),
                }
        except Exception:  # noqa: BLE001
            pass
    else:
        exit_code, recovery = run_native_recovery()

    incidents: list[dict] = []
    inc = maybe_incident_from_recovery(recovery)
    if inc is not None:
        meta = append_incident(inc)
        incidents.append({"id": meta["id"], "symptom": inc.symptom, "severity": inc.severity})

    health = probe_health(probe_binance=True)
    # capital_status INFO/OK on soak: do not open capital incidents (live thin limits only).
    if health.capital_status == "WARNING":
        from tools.ops.incident_collector import Incident

        meta = append_incident(
            Incident(
                severity="Medium",
                symptom=f"Capital limit warning: exposure={health.exposure_usdt}",
                impact="Capital Limit",
                evidence=f"max={health.capital_max_usdt}",
                action="Reduce exposure via venue/ops; do not raise limits during freeze",
            )
        )
        incidents.append({"id": meta["id"], "symptom": "capital warning", "severity": "Medium"})

    metrics = collect_metrics()
    append_metrics_history(metrics)
    report = build_report(
        exit_code=exit_code,
        recovery=recovery,
        metrics=metrics,
        health=health,
        incidents=incidents,
    )

    from tools.ops.health_score import (
        compute_from_report,
        load_drill_results,
        write_health_score,
    )

    health_score = compute_from_report(report, drill_results=load_drill_results())
    report["health_score"] = health_score
    report["next_milestone"] = health_score.get("next_milestone")
    report["human_action"] = health_score.get("human_action")
    report["human_action_required"] = health_score.get("human_action_required")
    write_health_score(health_score)

    stamp = date.today().isoformat()
    json_path = DAILY_DIR / f"daily-report-{stamp}.json"
    md_path = DAILY_DIR / f"daily-report-{stamp}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_daily_markdown(report), encoding="utf-8")

    try:
        from tools.ops.dashboard import write_dashboard

        write_dashboard(report=report)
    except Exception as exc:  # noqa: BLE001
        print(f"dashboard_write_failed={exc}")

    notify_result = None
    if not args.no_notify:
        day_n = report["soak_day"]
        hs = report.get("health_score") or {}
        status = hs.get("status") or report["verdict"]
        action = hs.get("human_action") or "NO"
        title = f"Native Soak Day{day_n} · {status}"
        if action == "ACTION REQUIRED" or report["verdict"] in {"BLOCKED", "INCIDENT"}:
            title = f"Native Soak Day{day_n} · ACTION REQUIRED · {status}"
        elif action == "CHECK":
            title = f"Native Soak Day{day_n} · CHECK · {status}"
        # Feishu card/body: dashboard only — no report paths / JSON
        body = render_notify_body(report)
        card = render_feishu_card(report)
        notifier = OpsNotifier()
        notify_result = notifier.send_daily(
            title=title, body=body, verdict=report["verdict"], card=card
        )
        if notify_result is not None and not notify_result.ok:
            from tools.ops.incident_collector import Incident

            append_incident(
                Incident(
                    severity="Low",
                    symptom="Notification failure",
                    impact="Notification",
                    evidence=json.dumps(notify_result.as_dict(), ensure_ascii=False)[:500],
                    action="Check SOAK_FEISHU_WEBHOOK / SOAK_SMTP_*",
                    resolution="OPEN",
                )
            )

    if args.json_stdout:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"verdict={report['verdict']} day={report['soak_day']} report={json_path}")
        if notify_result is not None:
            print(f"notify_ok={notify_result.ok}")

    if report["verdict"] in {"BLOCKED", "INCIDENT"}:
        return 2
    if report["verdict"] == "WARNING":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

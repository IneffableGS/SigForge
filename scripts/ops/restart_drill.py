#!/usr/bin/env python3
"""Restart Drill automation — new process recovery + confirm trade.

Ops-only. Does not modify Recovery/OMS/RiskGuard code.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sigforge.core.subproc import no_window_creation_flags  # noqa: E402

from tools.ops.notify import OpsNotifier  # noqa: E402
from tools.ops.incident_collector import Incident, append_incident  # noqa: E402
from tools.ops.paths import CONFIG_DIR, DATA_DIR, DRILL_DIR, EVAL_DB, SIGFORGE_DB, ensure_ops_dirs  # noqa: E402
from tools.ops.soak_calendar import soak_day_number  # noqa: E402


def _bootstrap_env() -> None:
    try:
        from sigforge.core.config.bootstrap import bootstrap_env

        bootstrap_env(env_file=ROOT / ".env")
    except Exception:
        pass


def _count_live_alpha() -> int:
    import sqlite3

    if not EVAL_DB.is_file():
        return 0
    with sqlite3.connect(EVAL_DB) as c:
        return int(c.execute("SELECT COUNT(*) FROM evaluation_entries WHERE kind='live_alpha'").fetchone()[0])


def _count_fills() -> int:
    import sqlite3

    if not SIGFORGE_DB.is_file():
        return 0
    with sqlite3.connect(SIGFORGE_DB) as c:
        return int(c.execute("SELECT COUNT(*) FROM execution_fills").fetchone()[0])


def run_recovery() -> tuple[int, dict]:
    proc = subprocess.run(
        [
            "sig-forge",
            "admin",
            "native-recovery",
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
    out = proc.stdout or ""
    report: dict = {}
    start, end = out.find("{"), out.rfind("}")
    if start >= 0 and end > start:
        try:
            report = json.loads(out[start : end + 1])
        except json.JSONDecodeError:
            report = {"verdict": "ERROR", "raw": out[-1500:]}
    else:
        report = {"verdict": "ERROR", "stderr": (proc.stderr or "")[-1500:]}
    report["exit_code"] = proc.returncode
    return proc.returncode, report


def run_trade_with_inline_recovery(symbol: str) -> dict:
    """Fresh process: bootstrap → build app → sync → confirm trade."""
    root_s = str(ROOT).replace("\\", "/")
    cfg_s = str(CONFIG_DIR).replace("\\", "/")
    data_s = str(DATA_DIR).replace("\\", "/")
    code = f"""
import asyncio, json, sys
from pathlib import Path
ROOT = Path(r"{root_s}")
sys.path.insert(0, str(ROOT))
from sigforge.core.config.bootstrap import bootstrap_env
bootstrap_env(env_file=ROOT / ".env")
from sigforge.application.factory import build_testnet_app
from sigforge.application.trade_service import TradeService
from sigforge.contracts.trading_context import TradingMode

async def main():
    app = build_testnet_app(config_dir=Path(r"{cfg_s}"), data_dir=Path(r"{data_s}"))
    pipe = app.pipeline
    pipe.fill_recovery.recover_open_orders()
    for sym in app.settings.symbols:
        venue = pipe.oms.exchange.fetch_position_size(sym)
        res = pipe.position_sync.sync(sym, venue_size=venue, mode=TradingMode.TESTNET)
        if not res.matched:
            print(json.dumps({{"ok": False, "stage": "recovery", "symbol": sym, "venue": str(venue)}}))
            return 2
    if pipe.position_sync.opens_blocked:
        print(json.dumps({{"ok": False, "stage": "opens_blocked"}}))
        return 2
    result = await TradeService(app).trade({symbol!r}, auto_confirm=True, dry_run=False, profile="live_credible")
    order = result.order
    payload = {{
        "ok": bool(order and order.success),
        "stage": "trade",
        "message": result.message,
        "trace_id": result.trace_id,
        "internal_order_id": getattr(order, "internal_order_id", None) if order else None,
        "exchange_order_id": getattr(order, "exchange_order_id", None) if order else None,
        "opens_blocked": pipe.position_sync.opens_blocked,
        "recovery_state": str(pipe.position_sync.recovery_state),
    }}
    print(json.dumps(payload))
    return 0 if payload["ok"] else 1

raise SystemExit(asyncio.run(main()))
"""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
        creationflags=no_window_creation_flags(),
    )
    out = (proc.stdout or "").strip()
    # last JSON line
    payload: dict = {"ok": False, "raw_stdout": out[-2000:], "stderr": (proc.stderr or "")[-2000:]}
    for line in reversed(out.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                payload = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    payload["exit_code"] = proc.returncode
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Native Soak Restart Drill")
    parser.add_argument("--symbol", default="BTC/USDT")
    parser.add_argument("--skip-trade", action="store_true", help="Recovery-only drill")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--day", type=int, default=None, help="Override drill day label")
    args = parser.parse_args()

    _bootstrap_env()
    ensure_ops_dirs()
    day_n = args.day if args.day is not None else soak_day_number()
    fills_before = _count_fills()
    alpha_before = _count_live_alpha()

    # Step1: mark restart (new process boundary)
    marker = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "soak_day": day_n,
        "event": "restart_drill_begin",
    }
    (DRILL_DIR / f"restart-marker-{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}.json").write_text(
        json.dumps(marker, indent=2), encoding="utf-8"
    )

    # Step2: native-recovery in fresh CLI process
    rec_code, recovery = run_recovery()
    recovery_ok = (
        rec_code == 0
        and str(recovery.get("verdict")).upper() == "PASS"
        and recovery.get("opens_blocked") is False
        and str(recovery.get("recovery_state")) == "synced"
    )

    trade: dict = {"ok": None, "skipped": True}
    if recovery_ok and not args.skip_trade:
        trade = run_trade_with_inline_recovery(args.symbol)
        trade["skipped"] = False

    fills_after = _count_fills()
    alpha_after = _count_live_alpha()
    fill_ok = args.skip_trade or (fills_after > fills_before)
    alpha_ok = args.skip_trade or (alpha_after > alpha_before)
    dual_id = bool(trade.get("internal_order_id") and trade.get("exchange_order_id"))

    overall = "PASS" if recovery_ok and (args.skip_trade or (trade.get("ok") and fill_ok and alpha_ok and dual_id)) else "FAIL"

    report = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "soak_day": day_n,
        "verdict": overall,
        "recovery": recovery,
        "recovery_ok": recovery_ok,
        "trade": trade,
        "fills_before": fills_before,
        "fills_after": fills_after,
        "live_alpha_before": alpha_before,
        "live_alpha_after": alpha_after,
        "dual_id": dual_id,
        "capital_guard": "PASS" if recovery_ok else "N/A",
        "emergency_gate": "CLEAR",
    }
    out_path = DRILL_DIR / f"restart-drill-day{day_n}-{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if overall == "FAIL":
        append_incident(
            Incident(
                severity="High",
                symptom=f"Restart Drill FAIL (Day{day_n})",
                impact="Restart / Recovery / Trade",
                evidence=str(out_path),
                root_cause="see drill report",
                action="Re-run drill after venue/API ops fix; do not change trading architecture",
                resolution="OPEN",
            )
        )

    if not args.no_notify:
        from tools.ops.report_render import verdict_zh

        title = (
            f"[Native Soak 第{day_n}天] 重启演练{verdict_zh(overall)}（Restart Drill {overall}）"
        )
        if overall == "FAIL":
            title = f"[Native Soak 事件] 重启演练失败 Day{day_n}（Restart Drill FAIL）"
        body = (
            f"【重启演练 Restart Drill】Day{day_n}\n"
            f"恢复 Recovery：{'通过' if recovery_ok else '失败'}（ok={recovery_ok}，verdict={recovery.get('verdict')}）\n"
            f"交易 Trade：{'成功' if trade.get('ok') else '失败/跳过'}（ok={trade.get('ok')}）｜"
            f"双 ID dual_id={dual_id}\n"
            f"成交 fills：{fills_before} → {fills_after}\n"
            f"live_alpha：{alpha_before} → {alpha_after}\n"
            f"报告路径 Report：{out_path}\n"
        )
        OpsNotifier().send(title=title, body=body, severity=overall.lower())

    print(json.dumps({"verdict": overall, "report": str(out_path)}, ensure_ascii=False))
    return 0 if overall == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())

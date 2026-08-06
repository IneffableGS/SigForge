from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from sigforge.application.first_live_bootstrap import (
    BootstrapConflict,
    BootstrapDenied,
)
from sigforge.cli.helpers import (
    analysis_app,
    console_safe,
    mode_from_args,
    parse_symbol_list,
    print_analyze_json,
    print_analyze_result,
    print_trade_result,
    symbol_registry,
    tradeable_snapshot,
)

def register_admin_parsers(parent, *, legacy: bool = False) -> None:
    prefix = "(legacy) use `sig-forge admin ...` — " if legacy else ""
    existing = set(parent.choices or ()) if legacy else set()

    def _add(name: str, **kwargs):
        if name in existing:
            return None
        return parent.add_parser(name, **kwargs)

    backtest = _add("backtest", help=f"{prefix}Trend-rule backtest on OHLCV")
    backtest.add_argument("symbol", default="BTC/USDT", nargs="?")
    backtest.add_argument("--json", action="store_true")

    outcomes = _add("outcomes", help=f"{prefix}Evaluate pending signal outcomes")
    outcomes.add_argument("--paper", action="store_true")
    outcomes.add_argument("--json", action="store_true")

    forecast_eval = _add("forecast-eval", help=f"{prefix}Evaluate pending L2 forecasts")
    forecast_eval.add_argument("--paper", action="store_true")
    forecast_eval.add_argument("--auto-retrain", action="store_true", help="Retrain ml-direction if quality is low")
    forecast_eval.add_argument("--json", action="store_true")

    retrain_check = _add(
        "forecast-retrain-check",
        help=f"{prefix}Check if ml-direction model should be retrained",
    )
    retrain_check.add_argument("--paper", action="store_true")
    retrain_check.add_argument("--min-evaluated", type=int, default=50)
    retrain_check.add_argument("--accuracy-threshold", type=float, default=0.52)
    retrain_check.add_argument("--json", action="store_true")

    forecast_retrain_admin = _add(
        "forecast-retrain",
        help=f"{prefix}Check quality and auto-retrain ml-direction if needed",
    )
    if forecast_retrain_admin is not None:
        forecast_retrain_admin.add_argument("symbol", default="BTC/USDT", nargs="?")
        forecast_retrain_admin.add_argument("--bars", type=int, default=300)
        forecast_retrain_admin.add_argument("--min-evaluated", type=int, default=50)
        forecast_retrain_admin.add_argument("--accuracy-threshold", type=float, default=0.52)
        forecast_retrain_admin.add_argument("--artifact-dir", default=None)
        forecast_retrain_admin.add_argument("--paper", action="store_true")
        forecast_retrain_admin.add_argument("--json", action="store_true")

    leaderboard = _add("leaderboard", help=f"{prefix}Agent win-rate leaderboard")
    leaderboard.add_argument("--regime", default=None)
    leaderboard.add_argument("--paper", action="store_true")

    alpha_report = _add("alpha-report", help=f"{prefix}Alpha OS metrics report")
    alpha_report.add_argument("--json", action="store_true")
    alpha_report.add_argument("--push-feishu", action="store_true", help="推送样本进度到飞书")

    ops_gate = _add("ops-gate", help=f"{prefix}Live Alpha Ops Gate Go/No-Go")
    if ops_gate is not None:
        ops_gate.add_argument("--json", action="store_true")
        ops_gate.add_argument("--push", action="store_true", help="Push ops gate summary to Feishu")
        ops_gate.add_argument("--phase", choices=["1", "2", "all"], default="all",
                              help="Ops gate phase (1=operational, 2=sample+capital, all=both)")

    daily_alpha = _add(
        "daily-alpha",
        help=f"{prefix}Daily alpha-report + JSON snapshot + Feishu (cron entrypoint)",
    )
    if daily_alpha is not None:
        daily_alpha.add_argument("--no-push-feishu", action="store_true")
        daily_alpha.add_argument("--quiet", action="store_true", help="Skip text report to stdout")

    execution_gap = _add("execution-gap", help=f"{prefix}Execution gap detail (FT vs expected fill)")
    if execution_gap is not None:
        execution_gap.add_argument("--json", action="store_true")
        execution_gap.add_argument("--limit", type=int, default=50)

    alpha_optimize = _add("alpha-optimize", help=f"{prefix}Propose/apply regime weights from live_alpha")
    if alpha_optimize is not None:
        alpha_optimize.add_argument("--apply", action="store_true", help="Write weights (requires optimizer_dry_run=false)")
        alpha_optimize.add_argument("--json", action="store_true")

    weights_status = _add("weights-status", help=f"{prefix}Show council regime weights and last patch")
    if weights_status is not None:
        weights_status.add_argument("--regime", default=None)
        weights_status.add_argument("--json", action="store_true")

    fill_ingest = _add("fill-ingest", help=f"{prefix}Ingest SignalBridge fills into ledger")
    if fill_ingest is not None:
        fill_ingest.add_argument("--paper", action="store_true")
        fill_ingest.add_argument("--json", action="store_true")

    offline_sizing = _add(
        "offline-sizing-train",
        help=f"{prefix}Train offline size multiplier from fill-ingest ledger",
    )
    if offline_sizing is not None:
        offline_sizing.add_argument("--apply", action="store_true", help="Enable offline_sizing in runtime after train")
        offline_sizing.add_argument("--json", action="store_true")

    doctor = _add("doctor", help=f"{prefix}Testnet API & data connectivity")
    native_recovery = _add(
        "native-recovery",
        help=f"{prefix}Explicit Native fill recover + position sync (Restart Mandatory)",
    )
    if native_recovery is not None:
        native_recovery.add_argument("--config-dir", default="config")
        native_recovery.add_argument("--data-dir", default="data")
        native_recovery.add_argument("--mode", choices=["testnet", "live"], default="testnet")
        native_recovery.add_argument("--all-symbols", action="store_true")
        native_recovery.add_argument("--skip-recover", action="store_true")
        native_recovery.add_argument("--skip-sync", action="store_true")
        native_recovery.add_argument("--report-path", default=None)
        native_recovery.add_argument("--json", action="store_true")

    ops_tick = _add("ops-health-tick", help=f"{prefix}Run one ops-reliability health tick (Phase 4)")
    if ops_tick is not None:
        ops_tick.add_argument("--data-dir", default="data")
        ops_tick.add_argument("--json", action="store_true")

    kill_cmd = _add(
        "kill",
        help=f"{prefix}Safety Kill Switch → HALTED (confirm=KILL_HALT)",
    )
    if kill_cmd is not None:
        kill_cmd.add_argument("--data-dir", default="data")
        kill_cmd.add_argument("--reason", default="ops_manual")
        kill_cmd.add_argument("--operator", default="ops")
        kill_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token KILL_HALT",
        )
        kill_cmd.add_argument("--json", action="store_true")

    resume_cmd = _add(
        "resume",
        help=f"{prefix}Explicit Safety resume HALTED→NORMAL (confirm=RESUME_TRADING; Truth Verified)",
    )
    if resume_cmd is not None:
        resume_cmd.add_argument("--data-dir", default="data")
        resume_cmd.add_argument("--reason", default="ops_resume")
        resume_cmd.add_argument("--operator", default="ops")
        resume_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token RESUME_TRADING",
        )
        resume_cmd.add_argument("--json", action="store_true")

    kill_status = _add("kill-status", help=f"{prefix}Show durable Kill / Safety state")
    if kill_status is not None:
        kill_status.add_argument("--data-dir", default="data")
        kill_status.add_argument("--json", action="store_true")

    flatten_cmd = _add(
        "flatten",
        help=f"{prefix}Emergency Flatten (confirm=FLATTEN_POSITION; venue-truth reduce-only)",
    )
    if flatten_cmd is not None:
        flatten_cmd.add_argument("--config-dir", default="config")
        flatten_cmd.add_argument("--data-dir", default="data")
        flatten_cmd.add_argument("--mode", choices=["testnet", "live"], default="testnet")
        flatten_cmd.add_argument("--reason", default="ops_flatten")
        flatten_cmd.add_argument("--operator", default="ops")
        flatten_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token FLATTEN_POSITION",
        )
        flatten_cmd.add_argument(
            "--symbols",
            default="",
            help="Comma-separated symbols (required for targeted flatten)",
        )
        flatten_cmd.add_argument("--json", action="store_true")

    bootstrap_request = _add(
        "bootstrap-request",
        help=f"{prefix}Request first-live bootstrap authorization (single-use nonce)",
    )
    if bootstrap_request is not None:
        bootstrap_request.add_argument("--data-dir", default="data")
        bootstrap_request.add_argument("--symbol", required=True)
        bootstrap_request.add_argument(
            "--ttl-min", type=int, default=1440, help="Authorization TTL in minutes"
        )
        bootstrap_request.add_argument("--reason", default="")
        bootstrap_request.add_argument("--json", action="store_true")

    bootstrap_authorize = _add(
        "bootstrap-authorize",
        help=f"{prefix}Authorize first-live bootstrap with nonce challenge",
    )
    if bootstrap_authorize is not None:
        bootstrap_authorize.add_argument("--data-dir", default="data")
        bootstrap_authorize.add_argument("--auth-id", required=True)
        bootstrap_authorize.add_argument(
            "--confirm", required=True, help="Challenge token <auth_id>:<nonce6>"
        )
        bootstrap_authorize.add_argument("--operator", default="")
        bootstrap_authorize.add_argument("--reason", default="")
        bootstrap_authorize.add_argument("--json", action="store_true")

    bootstrap_status = _add(
        "bootstrap-status",
        help=f"{prefix}Show first-live bootstrap state",
    )
    if bootstrap_status is not None:
        bootstrap_status.add_argument("--data-dir", default="data")
        bootstrap_status.add_argument("--json", action="store_true")

    bootstrap_release = _add(
        "bootstrap-release",
        help=f"{prefix}Release in-flight bootstrap (manual, after proof of no fill)",
    )
    if bootstrap_release is not None:
        bootstrap_release.add_argument("--data-dir", default="data")
        bootstrap_release.add_argument("--auth-id", required=True)
        bootstrap_release.add_argument(
            "--proof",
            required=True,
            help="Path to ReleaseProof JSON (VERIFIED_NO_FILL_NO_ORDER)",
        )
        bootstrap_release.add_argument("--reason", required=True)
        bootstrap_release.add_argument("--operator", default="")
        bootstrap_release.add_argument("--json", action="store_true")

    bootstrap_invalidate = _add(
        "bootstrap-invalidate",
        help=f"{prefix}Invalidate first-live bootstrap (manual abort)",
    )
    if bootstrap_invalidate is not None:
        bootstrap_invalidate.add_argument("--data-dir", default="data")
        bootstrap_invalidate.add_argument("--auth-id", required=True)
        bootstrap_invalidate.add_argument("--reason", required=True)
        bootstrap_invalidate.add_argument("--operator", default="")
        bootstrap_invalidate.add_argument("--json", action="store_true")

    reservation_status = _add(
        "reservation-status",
        help=f"{prefix}Show durable execution reservations",
    )
    if reservation_status is not None:
        reservation_status.add_argument("--data-dir", default="data")
        reservation_status.add_argument("--approval-id", default=None)
        reservation_status.add_argument("--json", action="store_true")

    reservation_clear = _add(
        "reservation-clear",
        help=f"{prefix}Manually clear an execution reservation (operator+reason+audit)",
    )
    if reservation_clear is not None:
        reservation_clear.add_argument("--data-dir", default="data")
        reservation_clear.add_argument("--approval-id", required=True)
        reservation_clear.add_argument("--reason", required=True)
        reservation_clear.add_argument("--operator", default="")
        reservation_clear.add_argument("--json", action="store_true")

    doctor.add_argument("--testnet", action="store_true", default=True)
    doctor.add_argument("symbol", default="BTC/USDT", nargs="?")
    doctor.add_argument("--model-health", action="store_true", help="L2 registry / providers / memory config (no model load)")
    doctor.add_argument(
        "--model-health-runtime",
        action="store_true",
        help="L2 dry-run probes (loads Kronos/TimesFM; run separately to avoid OOM)",
    )
    doctor.add_argument(
        "--model-health-embedding",
        action="store_true",
        help="Load local/OpenAI embedding and run encode smoke test",
    )
    doctor.add_argument(
        "--news-feeds",
        action="store_true",
        help="Probe configured RSS news_feeds (pip install sigforge[news])",
    )
    doctor.add_argument(
        "--market-data",
        action="store_true",
        help="Probe mainnet OHLCV for analyze path (min_ohlcv_bars guard)",
    )
    doctor.add_argument(
        "--secrets",
        action="store_true",
        help="List API keys / secrets fill status (never prints values)",
    )
    doctor.add_argument(
        "--layer-health",
        action="store_true",
        help="L1–L6 static layer health config (memory, ml-direction, scenario gates)",
    )
    doctor.add_argument("--json", action="store_true")

    retrain_sched = _add(
        "forecast-retrain-scheduler",
        help=f"{prefix}Run periodic auto-retrain checks (blocking loop)",
    )
    retrain_sched.add_argument("symbol", default="BTC/USDT", nargs="?")
    retrain_sched.add_argument("--interval-hours", type=float, default=None)
    retrain_sched.add_argument("--once", action="store_true", help="Run a single tick and exit")
    retrain_sched.add_argument("--paper", action="store_true")
    retrain_sched.add_argument("--json", action="store_true")

    freqtrade = _add("freqtrade-export", help=f"{prefix}Export analyze signal as Freqtrade JSON")
    freqtrade.add_argument("symbol", default="BTC/USDT", nargs="?")
    freqtrade.add_argument("--paper", action="store_true")
    freqtrade.add_argument("--out", default="data/freqtrade_signal.json")

    ft_backtest = _add("freqtrade-backtest", help=f"{prefix}Run or print Freqtrade backtest command")
    if ft_backtest is not None:
        ft_backtest.add_argument("--config", default=None)
        ft_backtest.add_argument("--timerange", default=None)

    ft_health = _add("freqtrade-health", help=f"{prefix}SignalBridge queue depth + process mode")

    ft_start = _add("freqtrade-start", help=f"{prefix}Print freqtrade trade start command")
    if ft_start is not None:
        ft_start.add_argument("--testnet", action="store_true")
        ft_start.add_argument("--live", action="store_true")

    ft_sync = _add("ft-sync-whitelist", help=f"{prefix}Factor rank → FT whitelist (+ optional config patch)")
    if ft_sync is not None:
        ft_sync.add_argument("--profile", default="live_alpha")
        ft_sync.add_argument("--timeframe", "-t", default=None)
        ft_sync.add_argument("--top", type=int, default=None)
        ft_sync.add_argument("--with-daily", action="store_true")
        ft_sync.add_argument("--apply-config", action="store_true", help="Patch execution.freqtrade.config_path")
        ft_sync.add_argument("--json", action="store_true")

    finrl = _add("finrl-experiment", help=f"{prefix}Gated FinRL position-sizing experiment")
    finrl.add_argument("--paper", action="store_true")
    finrl.add_argument("--json", action="store_true")

    live_pf = _add("live-preflight", help=f"{prefix}实盘可信前置检查（L2 模型 / ML artifact / 门禁）")
    live_pf.add_argument("symbol", default="BTC/USDT", nargs="?")
    live_pf.add_argument("--profile", default="live_credible")
    live_pf.add_argument("--json", action="store_true")

    live_gate = _add("live-gate", help=f"{prefix}Phase 6 Gate 证据包聚合（Go/No-Go 报告）")
    live_gate.add_argument("symbol", default="BTC/USDT", nargs="?")
    live_gate.add_argument("--save", action="store_true", help="写入 docs/hardening/Phase6_Gate_Evidence_<date>.md")
    live_gate.add_argument("--json", action="store_true", help="JSON 输出")
    live_gate.add_argument("--docs-dir", default="docs/hardening", help="报告搜索目录")
    obs_log = _add("observation-log", help=f"{prefix}Phase 6 观察窗事故记录（open/resolve/list）")
    obs_log.add_argument("action", choices=["open", "resolve", "list", "summary"], help="操作类型")
    obs_log.add_argument("--category", choices=["truth", "risk", "ops", "other"], default="other")
    obs_log.add_argument("--desc", default="", help="事故描述（open 用）")
    obs_log.add_argument("--id", default="", dest="event_id", help="事故 ID（resolve 用）")
    obs_log.add_argument("--explanation", default="", help="解释说明（resolve 用）")
    obs_log.add_argument("--log-path", default="data/obs/observation_window.jsonl", help="JSONL 存储路径")
    obs_log.add_argument("--json", action="store_true", help="JSON 输出")

    news_digest = _add(
        "news-digest",
        help=f"{prefix}RSS/headline digest via news_digest CognitionPlugin (read-only)",
    )
    if news_digest is not None:
        news_digest.add_argument("symbol", default="BTC/USDT", nargs="?")
        news_digest.add_argument("--json", action="store_true")

    etf_sync = _add(
        "etf-sync-farside",
        help=f"{prefix}Scrape Farside ETF tables → data/etf_flow/*.json",
    )
    if etf_sync is not None:
        etf_sync.add_argument(
            "--asset",
            choices=["btc", "eth", "sol", "hype", "all"],
            default="all",
        )
        etf_sync.add_argument("--json", action="store_true")

    san_sync = _add(
        "santiment-sync",
        help=f"{prefix}Pull Santiment metrics → data/santiment cache",
    )
    if san_sync is not None:
        san_sync.add_argument("--slug", default=None, help="Optional slug filter (e.g. bitcoin)")
        san_sync.add_argument("--json", action="store_true")


def _bootstrap_service(data_dir):
    from pathlib import Path

    from sigforge.application.first_live_bootstrap import FirstLiveBootstrap
    from sigforge.persistence.repository import Repository

    repo = Repository(Path(data_dir) / "sigforge.db")
    return FirstLiveBootstrap(repo, audit_dir=Path(data_dir) / "audit")


def _print_bootstrap(report: dict, *, json_out: bool) -> None:
    if json_out:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    for key, value in report.items():
        print(f"{key}: {value}")


def cmd_bootstrap_request(args) -> int:
    try:
        svc = _bootstrap_service(getattr(args, "data_dir", "data"))
        rec = svc.request(
            args.symbol,
            ttl_min=getattr(args, "ttl_min", 1440),
            reason=getattr(args, "reason", ""),
        )
    except (BootstrapConflict, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    challenge = f"{rec['auth_id']}:{rec['nonce']}"
    report = {
        "ok": True,
        "auth_id": rec["auth_id"],
        "symbol": rec["symbol"],
        "status": rec["status"],
        "ttl_min": rec["ttl_min"],
        "request_expires_at": rec["request_expires_at"],
        "challenge": challenge,
        "hint": f"admin bootstrap-authorize --auth-id {rec['auth_id']} --confirm {challenge}",
    }
    _print_bootstrap(report, json_out=bool(getattr(args, "json", False)))
    return 0


def cmd_bootstrap_authorize(args) -> int:
    try:
        svc = _bootstrap_service(getattr(args, "data_dir", "data"))
        confirm = args.confirm
        if ":" in confirm:
            confirm_auth, nonce = confirm.split(":", 1)
            if confirm_auth != args.auth_id:
                print("FAIL: confirm auth_id mismatch")
                return 1
        else:
            nonce = confirm
        rec = svc.authorize(
            args.auth_id,
            nonce,
            operator=getattr(args, "operator", ""),
            reason=getattr(args, "reason", ""),
        )
    except (BootstrapConflict, BootstrapDenied, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    report = {
        "ok": True,
        "auth_id": rec["auth_id"],
        "symbol": rec["symbol"],
        "status": rec["status"],
        "authorized_at": rec.get("authorized_at"),
        "authorized_by": rec.get("authorized_by"),
        "expires_at": rec.get("expires_at"),
    }
    _print_bootstrap(report, json_out=bool(getattr(args, "json", False)))
    return 0


def cmd_bootstrap_status(args) -> int:
    svc = _bootstrap_service(getattr(args, "data_dir", "data"))
    rec = svc.status()
    if rec is None:
        print("bootstrap-status: no authorization record")
        return 0
    report = {
        "ok": True,
        "auth_id": rec.get("auth_id"),
        "symbol": rec.get("symbol"),
        "status": rec.get("status"),
        "requested_at": rec.get("requested_at"),
        "authorized_at": rec.get("authorized_at"),
        "authorized_by": rec.get("authorized_by"),
        "expires_at": rec.get("expires_at"),
        "consumed_at": rec.get("consumed_at"),
        "fill_id": rec.get("fill_id"),
        "order_id": rec.get("order_id"),
        "correlation_id": rec.get("correlation_id"),
        "reservation_token": rec.get("reservation_token"),
        "invalidated_by": rec.get("invalidated_by"),
        "invalidate_reason": rec.get("invalidate_reason"),
    }
    _print_bootstrap(report, json_out=bool(getattr(args, "json", False)))
    return 0


def cmd_bootstrap_release(args) -> int:
    try:
        from pathlib import Path

        proof = json.loads(Path(args.proof).read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"FAIL: cannot read proof: {exc}")
        return 1
    try:
        svc = _bootstrap_service(getattr(args, "data_dir", "data"))
        rec = svc.release(
            args.auth_id,
            proof,
            operator=getattr(args, "operator", ""),
            reason=args.reason,
        )
    except (BootstrapConflict, BootstrapDenied, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    report = {
        "ok": True,
        "auth_id": rec["auth_id"],
        "status": rec["status"],
        "released_at": rec.get("released_at"),
        "released_by": rec.get("released_by"),
        "reason": rec.get("release_reason"),
    }
    _print_bootstrap(report, json_out=bool(getattr(args, "json", False)))
    return 0


def cmd_bootstrap_invalidate(args) -> int:
    try:
        svc = _bootstrap_service(getattr(args, "data_dir", "data"))
        rec = svc.invalidate(
            args.auth_id,
            operator=getattr(args, "operator", ""),
            reason=args.reason,
        )
    except (BootstrapConflict, BootstrapDenied, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    report = {
        "ok": True,
        "auth_id": rec["auth_id"],
        "status": rec["status"],
        "invalidated_at": rec.get("invalidated_at"),
        "invalidated_by": rec.get("invalidated_by"),
        "reason": rec.get("invalidate_reason"),
    }
    _print_bootstrap(report, json_out=bool(getattr(args, "json", False)))
    return 0


def cmd_reservation_status(args) -> int:
    from sigforge.application.execution_reservation import ExecutionReservation
    from sigforge.persistence.repository import Repository

    repo = Repository(Path(getattr(args, "data_dir", "data")) / "sigforge.db")
    svc = ExecutionReservation(repo, audit_dir=Path(getattr(args, "data_dir", "data")) / "audit")
    approval_id = getattr(args, "approval_id", None)
    rows = [svc.get(approval_id)] if approval_id else svc.status()
    rows = [r for r in rows if r is not None]
    report = {"ok": True, "reservations": rows}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if not rows:
            print("reservation-status: none")
        for r in rows:
            print(f"{r['approval_id']}: status={r['status']} acquired_at={r['acquired_at']}")
    return 0


def cmd_reservation_clear(args) -> int:
    from sigforge.application.execution_reservation import (
        ExecutionReservation,
        ReservationConflict,
        ReservationNotFound,
    )
    from sigforge.persistence.repository import Repository

    try:
        repo = Repository(Path(getattr(args, "data_dir", "data")) / "sigforge.db")
        svc = ExecutionReservation(
            repo, audit_dir=Path(getattr(args, "data_dir", "data")) / "audit"
        )
        row = svc.clear(
            args.approval_id,
            operator=getattr(args, "operator", ""),
            reason=args.reason,
        )
    except (ReservationConflict, ReservationNotFound, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    report = {
        "ok": True,
        "approval_id": row["approval_id"],
        "status": row["status"],
        "operator": row["operator"],
        "reason": row["reason"],
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"reservation-clear: {row['approval_id']} cleared (by {row['operator']})")
    return 0


def dispatch_admin(args) -> int:
    from sigforge.cli import forecast as forecast_cli

    cmd = args.admin_command
    if cmd == "backtest":
        return asyncio.run(forecast_cli.cmd_backtest(args))
    if cmd == "outcomes":
        return asyncio.run(forecast_cli.cmd_outcomes(args))
    if cmd == "forecast-eval":
        return asyncio.run(forecast_cli.cmd_forecast_eval(args))
    if cmd == "forecast-retrain-check":
        return forecast_cli.cmd_forecast_retrain_check(args)
    if cmd == "forecast-retrain":
        return forecast_cli.cmd_forecast_retrain(args)
    if cmd == "forecast-retrain-scheduler":
        return asyncio.run(forecast_cli.cmd_forecast_retrain_scheduler(args))
    if cmd == "leaderboard":
        return asyncio.run(cmd_leaderboard(args))
    if cmd == "alpha-report":
        return cmd_alpha_report(args)
    if cmd == "ops-gate":
        return cmd_ops_gate(args)
    if cmd == "daily-alpha":
        return cmd_daily_alpha(args)
    if cmd == "execution-gap":
        return cmd_execution_gap(args)
    if cmd == "alpha-optimize":
        return asyncio.run(cmd_alpha_optimize(args))
    if cmd == "weights-status":
        return cmd_weights_status(args)
    if cmd == "fill-ingest":
        return asyncio.run(cmd_fill_ingest(args))
    if cmd == "offline-sizing-train":
        return cmd_offline_sizing_train(args)
    if cmd == "doctor":
        return asyncio.run(cmd_doctor(args))
    if cmd == "native-recovery":
        from sigforge.cli.admin_native_recovery import cmd_native_recovery

        return cmd_native_recovery(args)
    if cmd == "ops-health-tick":
        from sigforge.cli.admin_ops import cmd_ops_health_tick

        return cmd_ops_health_tick(args)
    if cmd == "kill":
        from sigforge.cli.admin_kill import cmd_kill

        return cmd_kill(args)
    if cmd == "resume":
        from sigforge.cli.admin_kill import cmd_resume

        return cmd_resume(args)
    if cmd == "kill-status":
        from sigforge.cli.admin_kill import cmd_kill_status

        return cmd_kill_status(args)
    if cmd == "flatten":
        from sigforge.cli.admin_flatten import cmd_flatten

        return cmd_flatten(args)
    if cmd == "bootstrap-request":
        return cmd_bootstrap_request(args)
    if cmd == "bootstrap-authorize":
        return cmd_bootstrap_authorize(args)
    if cmd == "bootstrap-status":
        return cmd_bootstrap_status(args)
    if cmd == "bootstrap-release":
        return cmd_bootstrap_release(args)
    if cmd == "bootstrap-invalidate":
        return cmd_bootstrap_invalidate(args)
    if cmd == "reservation-status":
        return cmd_reservation_status(args)
    if cmd == "reservation-clear":
        return cmd_reservation_clear(args)
    if cmd == "freqtrade-export":
        return asyncio.run(cmd_freqtrade_export(args))
    if cmd == "freqtrade-backtest":
        return cmd_freqtrade_backtest(args)
    if cmd == "freqtrade-health":
        return cmd_freqtrade_health(args)
    if cmd == "freqtrade-start":
        return cmd_freqtrade_start(args)
    if cmd == "ft-sync-whitelist":
        return asyncio.run(cmd_ft_sync_whitelist(args))
    if cmd == "finrl-experiment":
        return asyncio.run(cmd_finrl_experiment(args))
    if cmd == "observation-log":
        return cmd_observation_log(args)
    if cmd == "live-gate":
        return cmd_live_gate(args)
    if cmd == "live-preflight":
        return cmd_live_preflight(args)
    if cmd == "news-digest":
        return asyncio.run(cmd_news_digest(args))
    if cmd == "etf-sync-farside":
        return cmd_etf_sync_farside(args)
    if cmd == "santiment-sync":
        return cmd_santiment_sync(args)
    return 1


def dispatch_legacy(command: str, args) -> int | None:
    """Top-level aliases for `sig-forge admin ...` commands (backward compatible)."""
    if command == "leaderboard":
        return asyncio.run(cmd_leaderboard(args))
    if command == "alpha-report":
        return cmd_alpha_report(args)
    if command == "doctor":
        return asyncio.run(cmd_doctor(args))
    if command == "freqtrade-export":
        return asyncio.run(cmd_freqtrade_export(args))
    if command == "finrl-experiment":
        return asyncio.run(cmd_finrl_experiment(args))
    return None


def cmd_live_preflight(args) -> int:
    import json

    from sigforge.application.live_credible import run_live_preflight
    from sigforge.application.factory import build_app

    app = build_app("paper", with_execution=False)
    report = run_live_preflight(app, args.symbol, profile=args.profile)
    if args.json:
        payload = {
            "symbol": report.symbol,
            "profile": report.profile,
            "ok": report.ok,
            "checks": [
                {"name": c.name, "ok": c.ok, "message": c.message, "hint": c.hint}
                for c in report.checks
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.lines()))
    return 0 if report.ok else 1


def cmd_live_gate(args) -> int:
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    from sigforge.application.factory import build_app
    from sigforge.application.phase6_gate import run_phase6_gate

    app = build_app("paper", with_execution=False)
    docs_dir = Path(args.docs_dir)
    report = run_phase6_gate(app, args.symbol, docs_dir=docs_dir)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.summary_lines()))

    if getattr(args, "save", False):
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = docs_dir / f"Phase6_Gate_Evidence_{date_str}.md"
        out_path.write_text(report.to_markdown(), encoding="utf-8")
        print(f"\nReport saved: {out_path}")

    return 0 if report.verdict == "GO" else 1

def cmd_observation_log(args) -> int:
    import json
    from pathlib import Path

    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(Path(args.log_path))
    action = args.action

    if action == "open":
        if not args.desc:
            print("ERROR: --desc required for open")
            return 1
        evt = log.open_event(args.category, args.desc)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[OPENED] id={evt.event_id}  category={evt.category}  {evt.timestamp}")
            print(f"  {evt.description}")
        return 0

    if action == "resolve":
        if not args.event_id:
            print("ERROR: --id required for resolve")
            return 1
        evt = log.resolve_event(args.event_id, args.explanation)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[RESOLVED] resolves={args.event_id}  {evt.timestamp}")
            print(f"  explanation: {evt.explanation}")
        return 0

    if action == "summary":
        s = log.summary()
        if args.json:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        else:
            clear = "YES (observation window CLEAR)" if s["observation_window_clear"] else "NO — open incidents remain"
            print(f"Total events : {s['total']}")
            print(f"Open         : {s['open']}")
            print(f"Resolved     : {s['resolved']}")
            print(f"Window clear : {clear}")
        return 0 if s["observation_window_clear"] else 1

    # action == "list"
    events = log.load()
    if args.json:
        print(json.dumps([e.to_dict() for e in events], ensure_ascii=False, indent=2))
    else:
        if not events:
            print("(no events)")
        for e in events:
            tag = "[ OPEN ]" if e.event_type == "open" else "[RESOLVE]"
            print(f"{tag} {e.event_id}  {e.category:6s}  {e.timestamp}  {e.description}")
            if e.explanation:
                print(f"          explanation: {e.explanation}")
    return 0

async def cmd_leaderboard(args) -> int:
    from sigforge.layer7_evolution.leaderboard import AgentLeaderboard

    app = analysis_app()
    if app.signal_store is None:
        print("signal store not configured")
        return 1
    lb = AgentLeaderboard(app.signal_store.db_path)
    print(lb.render_markdown(args.regime))
    return 0


def cmd_alpha_report(args) -> int:
    import asyncio

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.sample_progress import (
        build_live_sample_progress,
        render_sample_progress_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured")
        return 1
    if args.json:
        print(render_json(report))
    else:
        print(render_text(report))

    if getattr(args, "push_feishu", False) and app.evaluation_ledger and app.settings:
        progress = build_live_sample_progress(app.evaluation_ledger, app.settings.alpha)
        resp = FeishuNotifier().send_text(render_sample_progress_feishu(progress))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}")
            return 1
    return 0


def _freqtrade_health_ok(settings) -> bool | None:
    try:
        from sigforge.application.freqtrade_worker import bridge_health

        return bool(bridge_health(settings=settings).get("ok"))
    except Exception:
        return None


def _ops_gate_decay_monitor(app):
    if getattr(app, "settings", None) is None:
        return None
    from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor

    return build_alpha_decay_monitor(
        app.settings.alpha,
        getattr(app, "signal_store", None),
    )


def cmd_ops_gate(args) -> int:
    import sys
    from dataclasses import asdict

    from sigforge.layer7_evolution.alpha.ops_gate import (
        capital_thin_limits_configured,
        evaluate_ops_gate,
        evaluate_ops_gate_phased,
        render_ops_gate_feishu,
        render_ops_gate_phased_feishu,
    )
    from sigforge.application.emergency_gate import is_emergency_active
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    if app.evaluation_ledger is None or app.settings is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    phase_arg = getattr(args, "phase", "all")
    phase: int | str = int(phase_arg) if phase_arg in {"1", "2"} else "all"
    emergency_active = False
    if app.pipeline is not None and app.pipeline.trading_context is not None:
        emergency_active = is_emergency_active(app.pipeline.trading_context)

    capital_ok = capital_thin_limits_configured(
        capital_thin_limits_v0=app.settings.execution.capital_thin_limits_v0,
        live_capital_max_usdt=app.settings.capital_thin_limits.live_capital_max_usdt,
    )

    if app.settings.execution.ops_gate_phases_v0:
        result = evaluate_ops_gate_phased(
            app.evaluation_ledger,
            app.settings.alpha,
            emergency_active=emergency_active,
            capital_configured=capital_ok,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
            phase=phase,
        )
        render = render_ops_gate_phased_feishu(result)
        if args.json:
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        else:
            print(render)
        if getattr(args, "push", False):
            resp = FeishuNotifier().send_text(render)
            if not resp.get("ok"):
                print(f"feishu push failed: {resp}", file=sys.stderr)
                return 1
        return 1 if result.verdict == "no_go" else 0

    result = evaluate_ops_gate(
        app.evaluation_ledger,
        app.settings.alpha,
        ft_health_ok=_freqtrade_health_ok(app.settings),
        decay_monitor=_ops_gate_decay_monitor(app),
    )
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render_ops_gate_feishu(result))

    if getattr(args, "push", False):
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 1 if result.verdict == "no_go" else 0


def cmd_daily_alpha(args) -> int:
    import asyncio
    import sys
    from datetime import date
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.ops_gate import (
        evaluate_ops_gate,
        render_ops_gate_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    if not getattr(args, "quiet", False):
        print(render_text(report))

    out_dir = Path("data/ops")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    snapshot_path = out_dir / f"alpha-report-{stamp}.json"
    snapshot_path.write_text(render_json(report), encoding="utf-8")

    if not getattr(args, "no_push_feishu", False) and app.evaluation_ledger and app.settings:
        ops_result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(ops_result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 0


def _doctor_ops_gate_summary() -> dict | None:
    from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate

    try:
        app = analysis_app()
        if app.evaluation_ledger is None or app.settings is None:
            return None
        result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
    except Exception as exc:
        return {"status": "unavailable", "error": str(exc)}
    return {
        "status": "ok",
        "verdict": result.verdict,
        "reason": result.reason,
        "live_count": result.live_count,
        "soak_days": result.soak_days,
        "p50_gap_bps": result.p50_gap_bps,
        "excess_mean_bps": result.excess_mean_bps,
    }


def cmd_execution_gap(args) -> int:
    from sigforge.layer7_evolution.alpha.execution_gap import (
        build_execution_gap_report,
        render_execution_gap_json,
        render_execution_gap_text,
    )

    app = analysis_app()
    if app.evaluation_ledger is None:
        print("evaluation ledger not configured")
        return 1
    report = build_execution_gap_report(app.evaluation_ledger, limit=args.limit)
    if args.json:
        print(render_execution_gap_json(report))
    else:
        print(render_execution_gap_text(report))
    return 0


async def cmd_alpha_optimize(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.alpha.optimizer_run import run_alpha_optimize

    app = build_app("paper", with_execution=False)
    patch = await run_alpha_optimize(app, apply=args.apply)
    payload = patch.model_dump(mode="json")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(patch.message)
        if patch.adjustments:
            print(f"  regime={patch.regime}  dry_run={patch.dry_run}")
            for agent_id, delta in patch.adjustments.items():
                print(f"    {agent_id}: {delta:+.4f}")
    return 0 if patch.adjustments or "不足" not in patch.message else 1


def cmd_weights_status(args) -> int:
    import json

    from sigforge.layer7_evolution.service import get_last_weight_patch
    from sigforge.layer7_evolution.weights_status import build_weights_status, render_weights_status_text

    status = build_weights_status(
        "config",
        regime=args.regime,
        last_patch=get_last_weight_patch(),
    )
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(render_weights_status_text(status))
    return 0


async def cmd_fill_ingest(args) -> int:
    from sigforge.application.factory import build_app, build_fill_ingest_service

    mode = mode_from_args(args)
    app = build_app(mode, with_execution=True)
    svc = build_fill_ingest_service(app)
    if svc is None:
        print("fill ingest requires SignalBridge and evaluation ledger")
        return 1
    results = await svc.ingest_pending_async()
    if args.json:
        print(json.dumps({"ingested": len(results), "results": results}, ensure_ascii=False, indent=2))
    else:
        print(f"fill-ingest: processed={len(results)}")
        for row in results:
            print(
                f"  fill_id={row['fill_id']} trace={row['trace_id']} "
                f"status={row['status']} alpha_bps={row.get('alpha_bps')}"
            )
    return 0


def cmd_offline_sizing_train(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.rl.offline_sizing import (
        save_offline_sizing_policy,
        train_offline_sizing_policy,
    )

    app = build_app("paper", with_execution=False)
    if app.evaluation_ledger is None or app.settings is None:
        print("offline sizing requires evaluation ledger")
        return 1
    evo = app.settings.evolution
    policy = train_offline_sizing_policy(
        app.evaluation_ledger,
        min_samples=evo.offline_sizing_min_samples,
    )
    path = save_offline_sizing_policy(evo.offline_sizing_path, policy)
    if args.apply:
        print("note: set evolution.offline_sizing_enabled: true in config and restart serve")
    payload = {
        "path": str(path),
        "size_multiplier": policy.size_multiplier,
        "sharpe": policy.sharpe,
        "max_drawdown_pct": policy.max_drawdown_pct,
        "win_rate": policy.win_rate,
        "sample_n": policy.sample_n,
        "message": policy.message,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"offline-sizing saved to {path}")
        print(
            f"  multiplier={policy.size_multiplier:.3f} samples={policy.sample_n} "
            f"sharpe={policy.sharpe} max_dd_pct={policy.max_drawdown_pct}"
        )
        if policy.message:
            print(f"  {policy.message}")
    return 0 if policy.sample_n >= evo.offline_sizing_min_samples else 1


def print_secrets_block(secrets_report: dict) -> None:
    exists = secrets_report.get("env_file_exists")
    path = secrets_report.get("env_file_path", ".env")
    print(f"env_file={'found' if exists else 'missing'} path={path}")
    for row in secrets_report.get("secrets", []):
        status = row.get("status", "?")
        paid = row.get("paid", "")
        gate = row.get("config_gate")
        active = row.get("active")
        suffix = f" paid={paid}"
        if gate is not None:
            suffix += f" gate={gate} active={active}"
        if note := row.get("note"):
            suffix += f" ({note})"
        print(f"  {row['env_var']}: {status}{suffix}")
        print(f"    {row.get('purpose')}")
        print(f"    {row.get('website')}")
    if comp := secrets_report.get("composites"):
        print("composites:")
        for key, val in sorted(comp.items()):
            print(f"  {key}={val}")


def print_model_health_block(mh: dict) -> None:
    if reg := mh.get("forecast_registry"):
        missing = reg.get("missing") or []
        registered = reg.get("registered") or []
        print(f"L2 models registered={registered}")
        if missing:
            print(f"  missing/not-ready: {missing}")
            ml = reg.get("ml_direction") or {}
            if ml.get("enabled") and not ml.get("registered"):
                print(
                    f"  hint: ml-direction needs artifacts in {ml.get('artifact_dir')} "
                    "(run `sig-forge forecast-train BTC/USDT`)"
                )
    if runtime := mh.get("forecast_runtime"):
        for model_id, info in sorted(runtime.items()):
            status = info.get("status", "?")
            engine = info.get("engine", "")
            suffix = f" engine={engine}" if engine else ""
            if status == "fallback":
                err = info.get("load_error")
                if err:
                    suffix += f" load_error={err!r}"
            print(f"  L2 runtime {model_id}: {status}{suffix}")
    if fb := mh.get("forecast_fallback_models"):
        if fb:
            print(f"  L2 fallback active: {fb}")
    if dp := mh.get("data_providers"):
        for name, row in dp.items():
            print(f"  provider {name}: {row.get('status')}")
    if mem := mh.get("memory"):
        print(f"  memory backend={mem.get('backend')} embedding={mem.get('mode')}")
        if mem.get("model"):
            print(f"  embedding_model={mem.get('model')}")
        if mem.get("warning"):
            print(f"  memory warning: {mem['warning']}")
    if ep := mh.get("embedding_probe"):
        status = ep.get("status", "?")
        extra = ""
        if ep.get("dim"):
            extra = f" dim={ep['dim']} sample={ep.get('sample')}"
        if ep.get("error"):
            extra = f" error={ep['error']!r}"
        print(f"  embedding_probe: {status}{extra}")
    if mq := mh.get("ml_quality"):
        acc = mq.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"  ml-quality evaluated={mq['evaluated']} accuracy={acc_txt} "
            f"retrain={mq['should_retrain']} ({mq['reason']})"
        )


def print_layer_health_block(lh: dict) -> None:
    print(f"layer_health enabled={lh.get('enabled')} ok={lh.get('ok')}")
    for check in lh.get("checks") or []:
        status = "OK" if check.get("ok") else "FAIL"
        print(f"  [{status}] {check.get('layer')}: {check.get('message')}")
    if blocked := lh.get("blocked_at"):
        print(f"  blocked_at={blocked}")


def print_ops_gate_doctor_line(ops: dict) -> None:
    if ops.get("status") != "ok":
        print(f"ops_gate unavailable: {ops.get('error', 'unknown')}")
        return
    metrics = [f"live_count={ops.get('live_count')}"]
    if ops.get("soak_days") is not None:
        metrics.append(f"soak_days={ops['soak_days']:.1f}")
    if ops.get("p50_gap_bps") is not None:
        metrics.append(f"p50_gap_bps={ops['p50_gap_bps']:.2f}")
    if ops.get("excess_mean_bps") is not None:
        metrics.append(f"excess_mean_bps={ops['excess_mean_bps']:.2f}")
    print(
        f"ops_gate verdict={ops.get('verdict')} "
        f"reason={ops.get('reason')} "
        + " ".join(metrics)
    )


async def cmd_doctor(args) -> int:
    from sigforge.application.connectivity import probe_mainnet_market_data, probe_testnet_connectivity
    from sigforge.application.secrets_status import build_secrets_report
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.news_feed_check import probe_news_feeds
    from sigforge.layer7_evolution.quality_monitor import quality_report

    settings = load_sigforge_settings()
    report: dict = {}
    ok = True
    market_data = getattr(args, "market_data", False)
    news_feeds = getattr(args, "news_feeds", False)
    secrets_only = getattr(args, "secrets", False) and not market_data and not news_feeds
    layer_health_only = getattr(args, "layer_health", False)
    model_health_only = (
        getattr(args, "model_health", False)
        or getattr(args, "model_health_runtime", False)
        or getattr(args, "model_health_embedding", False)
        or layer_health_only
    ) and not market_data and not news_feeds and not secrets_only
    run_testnet = not market_data and not news_feeds and not model_health_only and not secrets_only

    if run_testnet:
        report = await probe_testnet_connectivity(symbol=args.symbol, settings=settings)
        ok = bool(report.get("ok"))
    else:
        if market_data:
            md = await probe_mainnet_market_data(symbol=args.symbol, settings=settings)
            report["market_data"] = md
            ok = ok and bool(md.get("ok"))
        if news_feeds:
            news_report = probe_news_feeds(settings.news_feeds)
            report["news_feeds"] = news_report
            ok = ok and bool(news_report.get("ok"))

    if getattr(args, "model_health", False) or getattr(args, "model_health_runtime", False) or getattr(
        args, "model_health_embedding", False
    ):
        import os
        from pathlib import Path

        from sigforge.layer1_data.sources.registry import data_providers_status
        from sigforge.layer2_forecast.evaluation import ForecastStore
        from sigforge.layer2_forecast.registry_report import (
            build_forecast_engine_for_doctor,
            build_model_health_runtime,
            forecast_registry_status,
        )
        from sigforge.layer6_memory.embedding import peek_embedding_backend, probe_embedding_smoke

        data_dir = Path("data")
        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        mh: dict = {}
        engine = None

        if getattr(args, "model_health", False):
            mh["data_providers"] = data_providers_status(settings)
            mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            engine = build_forecast_engine_for_doctor(settings, data_dir)
            mh["forecast_registry"] = forecast_registry_status(settings.forecast, engine)
            forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
            pred = settings.forecast.prediction
            rec = quality_report(
                forecast_store,
                min_evaluated=pred.retrain.min_evaluated,
                accuracy_threshold=pred.retrain.accuracy_threshold,
                brier_threshold=pred.retrain.brier_threshold,
            )
            mh["ml_quality"] = {
                "evaluated": rec.evaluated,
                "direction_accuracy": rec.direction_accuracy,
                "brier_score": rec.brier_score,
                "should_retrain": rec.should_retrain,
                "reason": rec.reason,
            }

        if getattr(args, "model_health_embedding", False):
            if "memory" not in mh:
                mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            mh["embedding_probe"] = await probe_embedding_smoke(
                settings.memory,
                openai_api_key=api_key,
            )

        if getattr(args, "model_health_runtime", False):
            if engine is None:
                engine = build_forecast_engine_for_doctor(settings, data_dir)
            runtime_block = await build_model_health_runtime(engine)
            mh["forecast_runtime"] = runtime_block["runtime"]
            mh["forecast_fallback_models"] = runtime_block["fallback_models"]

        report["model_health"] = mh

    if getattr(args, "layer_health", False):
        from pathlib import Path

        from sigforge.application.factory import _build_memory_store
        from sigforge.application.layer_health import assess_static_layer_health
        from sigforge.layer2_forecast.registry_report import build_forecast_engine_for_doctor

        data_dir = Path("data")
        memory = _build_memory_store(settings, data_dir)
        engine = build_forecast_engine_for_doctor(settings, data_dir)
        lh_report = assess_static_layer_health(settings, memory=memory, forecast_engine=engine)
        report["layer_health"] = {
            "enabled": settings.layer_health.enabled,
            **lh_report.model_dump(mode="json"),
        }
        ok = ok and lh_report.ok

    if getattr(args, "secrets", False):
        report["secrets"] = build_secrets_report(settings=settings)

    if not secrets_only:
        if ops_gate_summary := _doctor_ops_gate_summary():
            report["ops_gate"] = ops_gate_summary

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if run_testnet:
            if report.get("ok"):
                print(f"OK testnet connectivity symbol={report['symbol']}")
                print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
                print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
                if mh := report.get("model_health"):
                    print_model_health_block(mh)
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
            else:
                print(f"FAIL: {report.get('error')}")
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
                return 1
        else:
            if market_data:
                md = report.get("market_data", {})
                if md.get("ok"):
                    print(
                        f"OK mainnet market data symbol={md['symbol']} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    print(
                        f"  ohlcv_bars={md['ohlcv_bars']} (min={md['min_bars']}) "
                        f"last_close={md['last_close']}"
                    )
                    print(
                        f"  source={md.get('ohlcv_source')} funding={md.get('funding_rate')} "
                        f"oi={md.get('open_interest')} fgi={md.get('fear_greed_index')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
                else:
                    print(f"FAIL market data: {md.get('error')}")
                    print(
                        f"  ohlcv_bars={md.get('ohlcv_bars')} min={md.get('min_bars')} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
            if news_feeds:
                nf = report.get("news_feeds", {})
                if nf.get("ok"):
                    print(
                        f"OK news feeds configured={nf['configured']} "
                        f"ok={nf['ok_count']} fail={nf['fail_count']}"
                    )
                    for item in nf.get("feeds", []):
                        if item.get("ok"):
                            title = console_safe(item.get("sample_title") or "-")
                            print(f"  [OK] {item['url']} entries={item['entries']} sample={title!r}")
                        else:
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
                else:
                    print(f"FAIL news feeds: {nf.get('error')}")
                    if not nf.get("feedparser_installed"):
                        print("  提示: pip install sigforge[news]")
                    for item in nf.get("feeds", []):
                        if not item.get("ok"):
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
            if mh := report.get("model_health"):
                print_model_health_block(mh)
            if lh := report.get("layer_health"):
                print_layer_health_block(lh)
            if sec := report.get("secrets"):
                print_secrets_block(sec)
            if ops := report.get("ops_gate"):
                print_ops_gate_doctor_line(ops)
    return 0 if ok else 1


def cmd_freqtrade_backtest(args) -> int:
    from sigforge.application.freqtrade_worker import run_freqtrade_backtest

    return run_freqtrade_backtest(
        config=getattr(args, "config", None),
        timerange=getattr(args, "timerange", None),
    )


def cmd_freqtrade_health(args) -> int:
    from sigforge.application.freqtrade_worker import bridge_health
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    report = bridge_health(settings=settings)
    print(f"bridge_path={report['bridge_path']}")
    print(f"bridge_exists={report['bridge_exists']}")
    print(f"pending_count={report['pending_count']}")
    if report.get("process_mode"):
        print(f"process_mode={report['process_mode']}")
    if report.get("external_process"):
        print("note: execution.freqtrade.process=external — manage Freqtrade process yourself")
    if error := report.get("error"):
        print(f"error={error}")
        return 1
    return 0 if report.get("ok") else 1


def cmd_freqtrade_start(args) -> int:
    from sigforge.application.freqtrade_worker import format_freqtrade_start_command
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    testnet = getattr(args, "testnet", False)
    live = getattr(args, "live", False)
    if testnet and live:
        print("choose one of --testnet or --live")
        return 1
    mode = "testnet" if testnet else "live"
    cmd = format_freqtrade_start_command(settings, testnet=testnet)
    print(f"# Run from repo root ({mode}):")
    print(cmd)
    return 0


async def cmd_ft_sync_whitelist(args) -> int:
    from sigforge.application.whitelist_sync import sync_whitelist_from_profile

    app = analysis_app()
    snapshot = await sync_whitelist_from_profile(
        app,
        profile=args.profile,
        timeframe=getattr(args, "timeframe", None),
        top=args.top,
        with_daily=getattr(args, "with_daily", False),
        apply_config=getattr(args, "apply_config", False),
    )
    if args.json:
        print(json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"whitelist updated profile={snapshot.profile} count={len(snapshot.entries)}")
        for entry in snapshot.entries:
            score = entry.composite_score if entry.composite_score is not None else 0.0
            print(f"  {entry.symbol:16} {entry.pair:20} score={score:+.4f}")
    return 0


async def cmd_freqtrade_export(args) -> int:
    from sigforge.application.freqtrade_export import export_freqtrade_signals, write_freqtrade_export
    from sigforge.application.factory import AnalyzeService

    app = analysis_app()
    result = await AnalyzeService(app).analyze(args.symbol)
    payload = export_freqtrade_signals(
        symbol=result.symbol,
        trace_id=result.trace_id,
        intent=result.intent,
        decision_action=result.decision.action if result.decision else "hold",
        regime=result.regime,
        forecast_trend=result.forecast.trend if result.forecast else None,
        direction_prob=result.forecast.direction_prob if result.forecast else None,
    )
    path = write_freqtrade_export(args.out, payload)
    print(f"exported {path}")
    return 0


async def cmd_finrl_experiment(args) -> int:
    from sigforge.layer7_evolution.rl.experiment import PositionSizingExperiment

    app = analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1
    min_n = app.settings.evolution.finrl_min_forecasts if app.settings else 100
    finrl_cfg = app.settings.evolution.finrl if app.settings else None
    exp = PositionSizingExperiment(
        app.forecast_store,
        min_forecasts=min_n,
        timesteps=finrl_cfg.timesteps if finrl_cfg else 10_000,
        device=finrl_cfg.device if finrl_cfg else "auto",
    )
    result = await exp.run()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"finrl experiment: {result.get('status')} — {result.get('reason', result.get('experiment', ''))}")
    return 0


async def cmd_news_digest(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin, format_news_digest_text

    app = analysis_app()
    symbol = args.symbol or "BTC/USDT"
    settings = app.settings
    tf = settings.default_timeframe if settings else "1h"
    limit = settings.ohlcv_limit if settings else 100
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, timeframe=tf, ohlcv_limit=limit)
    )
    # Optional L1.5 enrich for metadata (no trade)
    try:
        from sigforge.intelligence.news_intelligence import NewsIntelligence

        llm_on = bool(settings and settings.forecast.news.llm_enabled) if settings else False
        await NewsIntelligence(llm_enabled=llm_on).enrich(snapshot)
    except Exception:
        pass
    plugin = NewsDigestPlugin()
    partial = await plugin.analyze(symbol, snapshot, list(snapshot.news or []))
    if args.json:
        print(
            json.dumps(
                {
                    "symbol": symbol,
                    "plugin_id": partial.plugin_id,
                    "sentiment_score": partial.sentiment_score,
                    "confidence": partial.confidence,
                    "market_summary": partial.market_summary,
                    "events": [
                        {"title": e.title, "impact": e.impact, "source": e.source}
                        for e in partial.key_events
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(console_safe(format_news_digest_text(symbol, partial)))
    return 0


def cmd_etf_sync_farside(args) -> int:
    """Scrape Farside ETF HTML tables into ``data/{etf_flow.dir}/*.json``."""
    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.sources.farside_etf import ASSET_URLS, sync_farside_all

    settings = load_sigforge_settings()
    data_dir = Path("data")
    etf_subdir = (settings.data_providers.etf_flow.dir or "etf_flow").strip() or "etf_flow"
    out_dir = data_dir / etf_subdir

    asset = getattr(args, "asset", "all") or "all"
    assets = list(ASSET_URLS.keys()) if asset == "all" else [asset.lower()]
    results = sync_farside_all(assets, out_dir=out_dir)

    payload = {
        "out_dir": str(out_dir),
        "requested": assets,
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"etf-sync-farside out_dir={out_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('asset')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1


def cmd_santiment_sync(args) -> int:
    """Pull Santiment metrics into ``data/{santiment.cache_dir}/{slug}/{metric}.json``."""
    import sys
    from pathlib import Path

    from sigforge.core.config.settings import load_provider_env_settings, load_sigforge_settings
    from sigforge.layer1_data.sources.santiment.sync import sync_santiment_all

    api_key = (load_provider_env_settings().santiment_api_key or "").strip()
    if not api_key:
        payload = {
            "error": "SANTIMENT_API_KEY missing",
            "ok": [],
            "fail": {},
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("santiment-sync: SANTIMENT_API_KEY missing", file=sys.stderr)
        return 1

    settings = load_sigforge_settings()
    san = settings.data_providers.santiment
    cache_name = (san.cache_dir or "santiment").strip() or "santiment"
    cache_dir = Path("data") / cache_name

    slug = getattr(args, "slug", None)
    slugs = [str(slug).strip()] if slug else list(san.slugs)
    metrics = list(san.metrics)
    results = asyncio.run(
        sync_santiment_all(
            cache_dir=cache_dir,
            api_key=api_key,
            slugs=slugs,
            metrics=metrics,
        )
    )

    payload = {
        "cache_dir": str(cache_dir),
        "requested": {"slugs": slugs, "metrics": metrics},
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"santiment-sync cache_dir={cache_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('slug')}/{row.get('metric')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1

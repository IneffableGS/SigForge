"""Explicit Native Recovery CLI — Execution Truth startup (Phase 1B)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.trading_context import TradingMode
from sigforge.layer5_execution.truth.skip_policy import (
    SkipFlagsForbiddenError,
    assert_skip_flags_allowed,
)
from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup


def run_native_recovery(
    *,
    config_dir: str | Path = "config",
    data_dir: str | Path = "data",
    mode: str = "demo",
    all_symbols: bool = False,
    skip_recover: bool = False,
    skip_sync: bool = False,
    report_path: str | Path | None = None,
) -> tuple[int, dict]:
    from sigforge.application.factory import build_demo_app, build_live_app

    config_dir = Path(config_dir)
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "config_dir": str(config_dir),
        "data_dir": str(data_dir),
        "skip_recover": bool(skip_recover),
        "skip_sync": bool(skip_sync),
    }

    # BLK-1: refuse before app build when flags violate Hard mode policy
    try:
        assert_skip_flags_allowed(
            mode=mode,
            skip_recover=skip_recover,
            skip_sync=skip_sync,
        )
    except SkipFlagsForbiddenError as exc:
        report["verdict"] = "ERROR"
        report["reason"] = "skip_flags_forbidden"
        report["error"] = str(exc)
        _write_report(data_dir, report, report_path)
        return 1, report

    if mode == "testnet":
        report["verdict"] = "ERROR"
        report["reason"] = "deprecated_testnet"
        report["error"] = (
            "classic Binance Futures Testnet (testnet.binancefuture.com) is "
            "retired and fail-closed; use --mode demo (--env demo) as the "
            "test environment"
        )
        _write_report(data_dir, report, report_path)
        return 3, report

    if mode == "live":
        app = build_live_app(config_dir=config_dir, data_dir=data_dir)
    elif mode == "demo":
        app = build_demo_app(config_dir=config_dir, data_dir=data_dir)
    else:
        report["verdict"] = "ERROR"
        report["reason"] = "unsupported_mode"
        report["error"] = f"unsupported native-recovery mode: {mode!r}"
        _write_report(data_dir, report, report_path)
        return 3, report

    pipe = app.pipeline
    report.update(
        {
            "mode": app.mode,
            "environment": mode,
            "backend": app.settings.execution.backend,
            "flags": {
                "recovery_v0": app.settings.execution.recovery_v0,
                "oms_lifecycle_v0": app.settings.execution.oms_lifecycle_v0,
                "fill_immutable_v0": bool(
                    getattr(app.settings.execution, "fill_immutable_v0", False)
                ),
                "native_alpha_projection_v0": app.settings.execution.native_alpha_projection_v0,
            },
        }
    )

    if pipe is None:
        report["verdict"] = "ERROR"
        report["reason"] = "no_execution_pipeline"
        return 1, report

    report["adapter"] = type(pipe.oms.exchange).__name__
    report["signal_bridge"] = pipe.signal_bridge is not None

    if app.settings.execution.backend != "native" or pipe.signal_bridge is not None:
        report["verdict"] = "ERROR"
        report["reason"] = "not_native_path"
        return 1, report

    if not pipe.recovery_v0 or pipe.position_sync is None or pipe.fill_recovery is None:
        report["verdict"] = "ERROR"
        report["reason"] = "recovery_not_wired"
        return 1, report

    configured = list(app.settings.symbols) if all_symbols else []
    startup = ExecutionTruthStartup(
        oms=pipe.oms,
        position_sync=pipe.position_sync,
        fill_recovery=pipe.fill_recovery,
        mode=TradingMode(app.mode),
        immutable_fills_enabled=bool(
            getattr(app.settings.execution, "fill_immutable_v0", False)
        ),
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    result = startup.run(
        configured_universe=configured,
        venue_connected=True,
        skip_recover=skip_recover,
        skip_sync=skip_sync,
    )

    report["recover_count"] = result.recover_count
    report["symbols"] = [
        {
            "symbol": symbol,
            "synced": True,
        }
        for symbol in result.symbols_synced
    ]
    if result.reconciliation.findings:
        report["symbols"] = [
            {
                "symbol": f.symbol,
                "oms_size": str(f.local_size),
                "venue_size": str(f.venue_size),
                "matched": f.local_size == f.venue_size,
                "alert": f.message,
            }
            for f in result.reconciliation.findings
        ] or report["symbols"]
    # Prefer per-sync detail when available from findings + synced list.
    if result.symbols_synced and not result.reconciliation.findings:
        report["empty_exposure_pass"] = len(result.symbols_synced) == 0
    if not result.symbols_synced and result.truth_verified:
        report["empty_exposure_pass"] = True

    report["opens_blocked"] = result.opens_blocked
    report["recovery_state"] = str(result.recovery_state)
    report["last_alert"] = pipe.position_sync.last_alert
    report["truth_verified"] = result.truth_verified
    report["reconciliation_pass"] = result.reconciliation.passed
    report["sev1_count"] = result.reconciliation.sev1_count
    if result.error:
        report["recover_error"] = result.error
        report["venue_error"] = result.error

    if result.error and not result.truth_verified:
        report["verdict"] = "ERROR"
        _write_report(data_dir, report, report_path)
        return 1, report

    if result.opens_blocked or not result.truth_verified:
        report["verdict"] = "BLOCKED"
        _write_report(data_dir, report, report_path)
        return 2, report

    report["verdict"] = "PASS"
    _write_report(data_dir, report, report_path)
    return 0, report


def _write_report(data_dir: Path, report: dict, report_path: str | Path | None) -> Path:
    ops = data_dir / "ops"
    ops.mkdir(parents=True, exist_ok=True)
    if report_path is not None:
        path = Path(report_path)
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = ops / f"recovery-report-{ts}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    report["report_path"] = str(path)
    return path


def cmd_native_recovery(args) -> int:
    code, report = run_native_recovery(
        config_dir=getattr(args, "config_dir", "config"),
        data_dir=getattr(args, "data_dir", "data"),
        mode=getattr(args, "mode", "demo"),
        all_symbols=getattr(args, "all_symbols", False),
        skip_recover=getattr(args, "skip_recover", False),
        skip_sync=getattr(args, "skip_sync", False),
        report_path=getattr(args, "report_path", None),
    )
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"native-recovery: {report.get('verdict')} "
            f"opens_blocked={report.get('opens_blocked')} "
            f"truth_verified={report.get('truth_verified')}"
        )
        if report.get("report_path"):
            print(f"report: {report['report_path']}")
    return code
